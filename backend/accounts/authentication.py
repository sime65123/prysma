from rest_framework.authentication import SessionAuthentication


class SessionAuth401(SessionAuthentication):
    """Authentification par session (cookie), avec un vrai 401 quand on n'est pas connecté.

    Sans `authenticate_header`, DRF répondrait 403 : le front ne pourrait pas
    distinguer « pas connecté » de « interdit ».
    """

    def authenticate_header(self, request):
        return "Session"
