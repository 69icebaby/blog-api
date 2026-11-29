from rest_framework_simplejwt.views import TokenRefreshView

from .constant import ACCESS_TOKEN_HEADER


class HeaderTokenRefreshView(TokenRefreshView):
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        access_token = response.data.pop("access", None)
        if access_token is not None:
            response[ACCESS_TOKEN_HEADER] = access_token
        return response
