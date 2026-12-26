from streamlit.testing.v1 import AppTest

from glp1.model import ROOT


def test_app_runs_and_reacts():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not app.exception
    assert app.metric[0].delta.startswith("-2.10%")  # central case, age 45
    app.slider[1].set_value(0.0).run()               # no cut in death rates
    assert not app.exception and "0.00%" in app.metric[0].delta
