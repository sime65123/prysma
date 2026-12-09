from django.conf import settings
from django.http import Http404
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.views import error_response, single_error

from . import charts
from .clean_views import FrameError, frame_of
from .models import Chart, Dashboard, Dataset
from .views import _Err, clean_name, own_dataset, own_project


def chart_error(exc: charts.ChartError) -> Response:
    return error_response({"chart": [_Err(exc.code)]}, **exc.extra)


def own_chart(request, pk) -> Chart:
    try:
        return Chart.objects.select_related("dataset__project").get(pk=pk, dataset__project__owner=request.user)
    except (Chart.DoesNotExist, ValueError):
        raise Http404 from None


def own_dashboard(request, pk) -> Dashboard:
    try:
        return Dashboard.objects.select_related("project").get(pk=pk, project__owner=request.user)
    except (Dashboard.DoesNotExist, ValueError):
        raise Http404 from None


def chart_json(c: Chart) -> dict:
    return {"id": c.id, "dataset": str(c.dataset_id), "title": c.title, "spec": c.spec, "created_at": c.created_at}


def data_or_error(df, spec) -> dict:
    """Données d'un graphique, ou {"error": {...}} si le tableau a changé et que le graphique n'est plus valide."""
    try:
        return {"data": charts.chart_data(df, spec)}
    except charts.ChartError as e:
        return {"error": {"code": e.code, **e.extra}}


class ChartListView(APIView):
    parser_classes = [JSONParser]

    def get(self, request, pk):
        d = own_dataset(request, pk)
        return Response([chart_json(c) for c in d.charts.all()])

    def post(self, request, pk):
        d = own_dataset(request, pk)
        title = clean_name(request.data.get("title"), "")
        if not title:
            return error_response({"title": [_Err("required")]})
        if d.charts.count() >= settings.MAX_CHARTS_PER_DATASET:
            return single_error("chart_limit", status.HTTP_403_FORBIDDEN, max=settings.MAX_CHARTS_PER_DATASET)
        try:
            spec = charts.validate_spec(request.data.get("spec"))
            charts.chart_data(frame_of(d), spec)  # refuse un graphique qui ne se calcule pas
        except charts.ChartError as e:
            return chart_error(e)
        except FrameError as e:
            return e.response
        c = Chart.objects.create(dataset=d, title=title, spec=spec)
        return Response(chart_json(c), status=status.HTTP_201_CREATED)


class ChartPreviewView(APIView):
    parser_classes = [JSONParser]

    def post(self, request, pk):
        d = own_dataset(request, pk)
        try:
            spec = charts.validate_spec(request.data.get("spec"))
            return Response(charts.chart_data(frame_of(d), spec))
        except charts.ChartError as e:
            return chart_error(e)
        except FrameError as e:
            return e.response


class ChartSuggestionsView(APIView):
    def get(self, request, pk):
        d = own_dataset(request, pk)
        try:
            df = frame_of(d)
        except FrameError as e:
            return e.response
        profile = (d.clean_state or {}).get("profile") or d.profile
        if not profile:
            return Response([])
        out = []
        for spec in charts.suggest(df, profile):
            why = spec.pop("why", None)
            out.append({"spec": spec, "why": why, "data": charts.chart_data(df, spec)})
        return Response(out)


class ChartDetailView(APIView):
    parser_classes = [JSONParser]

    def get(self, request, pk):
        c = own_chart(request, pk)
        try:
            df = frame_of(c.dataset)
        except FrameError as e:
            return e.response
        return Response({**chart_json(c), **data_or_error(df, c.spec)})

    def patch(self, request, pk):
        c = own_chart(request, pk)
        if "title" in request.data:
            title = clean_name(request.data.get("title"), "")
            if not title:
                return error_response({"title": [_Err("required")]})
            c.title = title
        if "spec" in request.data:
            try:
                c.spec = charts.validate_spec(request.data["spec"])
                charts.chart_data(frame_of(c.dataset), c.spec)
            except charts.ChartError as e:
                return chart_error(e)
            except FrameError as e:
                return e.response
        c.save()
        return Response(chart_json(c))

    def delete(self, request, pk):
        c = own_chart(request, pk)
        for dash in Dashboard.objects.filter(project=c.dataset.project):
            if c.id in dash.chart_ids:
                dash.chart_ids = [i for i in dash.chart_ids if i != c.id]
                dash.save(update_fields=["chart_ids", "updated_at"])
        c.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def dashboard_json(dash: Dashboard) -> dict:
    return {"id": dash.id, "project": dash.project_id, "name": dash.name, "chart_ids": dash.chart_ids, "updated_at": dash.updated_at}


def clean_chart_ids(project, raw) -> list[int]:
    if not isinstance(raw, list) or len(raw) > settings.MAX_CHARTS_PER_DASHBOARD or len(set(map(str, raw))) != len(raw):
        raise ValueError
    if any(isinstance(i, bool) or not isinstance(i, int) for i in raw):
        raise ValueError
    found = set(Chart.objects.filter(pk__in=raw, dataset__project=project).values_list("id", flat=True))
    if found != set(raw):
        raise ValueError
    return raw


class DashboardListView(APIView):
    parser_classes = [JSONParser]

    def get(self, request, pk):
        p = own_project(request, pk)
        return Response([dashboard_json(x) for x in p.dashboards.all()])

    def post(self, request, pk):
        p = own_project(request, pk)
        name = clean_name(request.data.get("name"), "")
        if not name:
            return error_response({"name": [_Err("required")]})
        if p.dashboards.count() >= settings.MAX_DASHBOARDS_PER_PROJECT:
            return single_error("dashboard_limit", status.HTTP_403_FORBIDDEN, max=settings.MAX_DASHBOARDS_PER_PROJECT)
        try:
            ids = clean_chart_ids(p, request.data.get("chart_ids", []))
        except ValueError:
            return error_response({"chart_ids": [_Err("invalid")]})
        return Response(dashboard_json(Dashboard.objects.create(project=p, name=name, chart_ids=ids)), status=status.HTTP_201_CREATED)


class DashboardDetailView(APIView):
    parser_classes = [JSONParser]

    def get(self, request, pk):
        dash = own_dashboard(request, pk)
        by_id = {c.id: c for c in Chart.objects.filter(pk__in=dash.chart_ids).select_related("dataset")}
        frames: dict = {}
        items = []
        for cid in dash.chart_ids:
            c = by_id.get(cid)
            if c is None:
                continue
            try:
                if c.dataset_id not in frames:
                    frames[c.dataset_id] = frame_of(c.dataset)
                extra = data_or_error(frames[c.dataset_id], c.spec)
            except FrameError:
                extra = {"error": {"code": "file_unavailable"}}
            items.append({**chart_json(c), "dataset_name": c.dataset.name, **extra})
        return Response({**dashboard_json(dash), "charts": items})

    def patch(self, request, pk):
        dash = own_dashboard(request, pk)
        if "name" in request.data:
            name = clean_name(request.data.get("name"), "")
            if not name:
                return error_response({"name": [_Err("required")]})
            dash.name = name
        if "chart_ids" in request.data:
            try:
                dash.chart_ids = clean_chart_ids(dash.project, request.data["chart_ids"])
            except ValueError:
                return error_response({"chart_ids": [_Err("invalid")]})
        dash.save()
        return Response(dashboard_json(dash))

    def delete(self, request, pk):
        own_dashboard(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


_ = Dataset
