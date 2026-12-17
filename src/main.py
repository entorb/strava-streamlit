"""Main file."""
# ruff: noqa: E402

import tracemalloc
from time import time

import streamlit as st

# needs to be first streamlit command, so placed before the imports
st.set_page_config(page_title="Strava Äpp V2", page_icon=None, layout="wide")

from helper import ENV
from helper_api import StravaUnauthorizedError
from helper_logging import get_logger_from_filename, init_logging
from helper_login import (
    init_dev_session_state,
    perform_login,
    token_refresh_if_needed,
)
from helper_ui_components import create_navigation_menu

# tracemalloc is process-global and slows every allocation, so not in PROD
MEASURE_MEMORY = ENV == "Local"
init_logging()
_LOGGER = get_logger_from_filename(__file__)


def init_sentry() -> None:
    """Initialize Sentry exception tracking/alerting."""
    import sentry_sdk  # noqa: PLC0415

    sentry_sdk.init(
        dsn=st.secrets["sentry_dsn"],
        environment=ENV,
        # replaces send_default_pii (removed in v3)
        data_collection={"user_info": False},
        max_request_body_size="never",
        traces_sample_rate=0.0,
        # auto integrations import every installed SDK (RAM), errors come via logging
        auto_enabling_integrations=False,
    )


def init_matomo() -> None:
    """Initialize Matomo access stats, via JavaScript snippet."""
    st.html(
        """
<script>
var _paq = window._paq = window._paq || [];
_paq.push(['trackPageView']);
_paq.push(['enableLinkTracking']);
(function() {
    var u="https://entorb.net/stats/matomo/";
    _paq.push(['setTrackerUrl', u+'matomo.php']);
    _paq.push(['setSiteId', '8']);
    var d=document, g=d.createElement('script'), s=d.getElementsByTagName('script')[0];
    g.async=true; g.src=u+'matomo.js'; s.parentNode.insertBefore(g,s);
})();
</script>
    """,
        unsafe_allow_javascript=True,
    )


def main() -> None:  # noqa: D103
    if ENV == "PROD":
        init_sentry()
        init_matomo()

    if ENV == "Local":
        init_dev_session_state()

    if "TOKEN" not in st.session_state:
        perform_login()

    if "TOKEN" in st.session_state:
        # check if we need to refresh the token
        token_refresh_if_needed()

        st.logo(
            "src/strava-resources/api_logo_pwrdBy_strava_stack_light.svg", size="large"
        )
        if MEASURE_MEMORY:
            tracemalloc.start()
        time_start = time()
        page = create_navigation_menu()
        pagename = page.url_path or "main"
        st.title(page.title)

        page.run()

        time_end = time()
        log_line = f"stats: {pagename},{round(time_end - time_start, 1)}s"

        if MEASURE_MEMORY:
            max_bytes = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            log_line += f",{round(max_bytes / 1_048_576, 1)}MB"
        _LOGGER.info(log_line)


if __name__ == "__main__":
    try:
        main()
    except StravaUnauthorizedError:
        _LOGGER.warning("Strava token unauthorized (revoked or deleted)")
        st.session_state.clear()
        st.warning("Strava access expired or revoked, please reload and log in again.")
        st.stop()
    except Exception as e:
        # automatically triggered by logger.exception
        # sentry_sdk.capture_exception(e)
        _LOGGER.exception("Exception:")
        # no tracebacks for users in PROD, Sentry has the details
        if ENV == "PROD":
            st.error("Unexpected error, it was logged. Please reload and try again.")
        else:
            st.exception(e)
        st.stop()
