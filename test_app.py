# -*- coding: utf-8 -*-
from streamlit.testing.v1 import AppTest
at = AppTest.from_file("app.py", default_timeout=150)
at.run()
print("exceptions:", len(at.exception))
for e in at.exception:
    print("EXC:", e.value)
print("plotly charts:", len(at.get("plotly_chart")))
print("markdown blocks:", len(at.markdown))
print("dataframes:", len(at.dataframe))
print("metrics:", len(at.metric))