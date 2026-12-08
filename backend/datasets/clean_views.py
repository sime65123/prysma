import re

from django.db import transaction
from django.http import HttpResponse
from django.utils.text import slugify
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.views import error_response, single_error

from . import cleaning, reading
from .models import CleaningStep, Dataset
from .views import _Err, own_dataset

MAX_STEPS = 100
FORMULA = re.compile(r"^[=+@]")


class FrameError(Exception):
    def __init__(self, response: Response):
        self.response = response


def frame_of(d: Dataset, steps=None):
    """Tableau d'origine + étapes enregistrées. Lève FrameError (avec réponse prête) si impossible."""
    try:
        df = reading.load(d.file.path, d.fmt, d.options).df
    except (reading.ReadError, FileNotFoundError):
        raise FrameError(single_error("file_unavailable", status.HTTP_410_GONE)) from None
    for st in d.steps.all() if steps is None else steps:
        try:
            df, _ = cleaning.apply_step(df, st.op, st.params)
        except cleaning.OpError:
            raise FrameError(single_error("steps_invalid", status.HTTP_409_CONFLICT)) from None
    return df


def step_json(st: CleaningStep) -> dict:
    return {"order": st.order, "op": st.op, "params": st.params, "summary": st.summary, "created_at": st.created_at}


def refresh_state(d: Dataset, df) -> dict:
    profile = cleaning.profile_of(df) if d.steps.exists() else d.profile
    state = {"profile": profile, "suggestions": cleaning.suggest(df, profile)}
    d.clean_state = state
    d.save(update_fields=["clean_state"])
    return state


def state_response(d: Dataset, df=None, **extra) -> dict:
    if d.clean_state is None:
        df = frame_of(d) if df is None else df
        refresh_state(d, df)
    st = d.clean_state
    steps = [step_json(s) for s in d.steps.all()]
    p = st["profile"]
    return {"steps": steps, "profile": p, "suggestions": st["suggestions"], "n_rows": p["n_rows"], "n_cols": p["n_cols"], "original": {"n_rows": d.n_rows, "n_cols": d.n_cols, "issues": (d.profile or {}).get("issues")}, **extra}


def op_error(exc: cleaning.OpError) -> Response:
    extra = {k: v for k, v in exc.extra.items()}
    code = exc.code
    return error_response({"operation": [_Err(code)]}, **extra)


class CleanStateView(APIView):
    def get(self, request, pk):
        d = own_dataset(request, pk)
        try:
            return Response(state_response(d))
        except FrameError as e:
            return e.response


def read_op(request):
    op = request.data.get("op")
    params = request.data.get("params", {})
    if not isinstance(op, str) or not isinstance(params, dict):
        return None, None
    return op, params


class DryRunView(APIView):
    parser_classes = [JSONParser]

    def post(self, request, pk):
        d = own_dataset(request, pk)
        op, params = read_op(request)
        if op is None:
            return error_response({"operation": [_Err("invalid_params")]})
        try:
            df = frame_of(d)
            return Response(cleaning.dry_run(df, op, params))
        except FrameError as e:
            return e.response
        except cleaning.OpError as exc:
            return op_error(exc)


class StepsView(APIView):
    parser_classes = [JSONParser]

    def post(self, request, pk):
        d = own_dataset(request, pk)
        op, params = read_op(request)
        if op is None:
            return error_response({"operation": [_Err("invalid_params")]})
        if d.steps.count() >= MAX_STEPS:
            return single_error("too_many_steps", status.HTTP_403_FORBIDDEN)
        try:
            df = frame_of(d)
            df, summary = cleaning.apply_step(df, op, params)
        except FrameError as e:
            return e.response
        except cleaning.OpError as exc:
            return op_error(exc)
        with transaction.atomic():
            CleaningStep.objects.create(dataset=d, order=d.steps.count(), op=op, params=params, summary=summary)
            refresh_state(d, df)
            body = state_response(d)
        return Response(body, status=status.HTTP_201_CREATED)

    def delete(self, request, pk):
        """Annule toutes les étapes : retour au fichier d'origine."""
        d = own_dataset(request, pk)
        with transaction.atomic():
            d.steps.all().delete()
            d.clean_state = None
            d.save(update_fields=["clean_state"])
        try:
            return Response(state_response(d))
        except FrameError as e:
            return e.response


class UndoLastView(APIView):
    def delete(self, request, pk):
        d = own_dataset(request, pk)
        last = d.steps.order_by("-order").first()
        if last is None:
            return single_error("no_steps", status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            last.delete()
            d.clean_state = None
            d.save(update_fields=["clean_state"])
        try:
            return Response(state_response(d))
        except FrameError as e:
            return e.response


class ReplayView(APIView):
    """Copie les étapes d'un autre fichier de l'utilisateur ; celles qui ne s'appliquent pas sont ignorées et listées."""

    parser_classes = [JSONParser]

    def post(self, request, pk):
        d = own_dataset(request, pk)
        try:
            source = own_dataset(request, request.data.get("source"))
        except Exception:  # noqa: BLE001 - identifiant absent, mal formé ou étranger : même réponse
            return error_response({"source": [_Err("unknown_source")]})
        if source.pk == d.pk:
            return error_response({"source": [_Err("same_dataset")]})
        todo = [(s.op, s.params) for s in source.steps.all()]
        if not todo:
            return error_response({"source": [_Err("no_steps")]})
        if d.steps.count() + len(todo) > MAX_STEPS:
            return single_error("too_many_steps", status.HTTP_403_FORBIDDEN)
        try:
            df = frame_of(d)
        except FrameError as e:
            return e.response
        df, applied, skipped = cleaning.replay(df, todo)
        with transaction.atomic():
            start = d.steps.count()
            for i, a in enumerate(applied):
                CleaningStep.objects.create(dataset=d, order=start + i, op=a["op"], params=a["params"], summary=a["summary"])
            refresh_state(d, df)
            body = state_response(d, df=df, applied=len(applied), skipped=skipped)
        return Response(body)


def _safe_csv(df):
    out = df.copy()
    for c in out.columns:
        if cleaning._is_text(out[c]):
            out[c] = out[c].map(lambda v: "'" + v if isinstance(v, str) and FORMULA.match(v) else v)
    return out


class ExportView(APIView):
    def get(self, request, pk):
        d = own_dataset(request, pk)
        try:
            df = frame_of(d)
        except FrameError as e:
            return e.response
        body = _safe_csv(df).to_csv(index=False).encode("utf-8-sig")
        name = (slugify(d.name) or "dataset") + ("_clean" if d.steps.exists() else "") + ".csv"
        resp = HttpResponse(body, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{name}"'
        return resp


_ = Dataset  # (modèle utilisé par les annotations de type)
