"""Weather downloads use the Windows Python runtime, including on the intranet."""
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from frontend.paths import weather_access


class NoRedirect(HTTPRedirectHandler):
    # Never follow a redirect to a different data service or a login page.
    def redirect_request(self, *args):
        return None


def open_weather(url, *, params=None, timeout=45):
    if not weather_access():
        raise RuntimeError("已关闭联网更新")
    if urlsplit(url).netloc not in ("nomads.ncep.noaa.gov", "view.eumetsat.int") or not url.startswith("https://"):
        raise ValueError("不支持的气象数据源")
    if params:
        url += "?" + urlencode(params)
    return build_opener(NoRedirect).open(url, timeout=timeout)
