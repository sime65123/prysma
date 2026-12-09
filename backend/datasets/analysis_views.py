from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.views import error_response

from . import analysis
from .clean_views import FrameError, frame_of
from .views import _Err, own_dataset


class AnalysisView(APIView):
    """Calcule un regroupement ou un classement sur le tableau nettoyé (rien n'est enregistré)."""

    parser_classes = [JSONParser]

    def post(self, request, pk):
        d = own_dataset(request, pk)
        try:
            return Response(analysis.run(frame_of(d), request.data))
        except analysis.AnalysisError as exc:
            return error_response({"analysis": [_Err(exc.code)]}, **exc.extra)
        except FrameError as e:
            return e.response
