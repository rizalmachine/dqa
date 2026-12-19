import pathlib
import re
import sys

path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "examples/sample_events.dqa.html")
text = path.read_text(encoding="utf-8")

checks = re.findall(r"<section class='check'>.*?</section>", text, re.S)
print("file bytes:", len(text.encode("utf-8")))
print("check sections:", len(checks))
print("detail rows:", text.count("<tr>"))
print("script tags:", text.count("<script"))
print("external references:", text.count("http"))
print("unclosed divs:", text.count("<div") - text.count("</div>"))
print("unclosed sections:", text.count("<section") - text.count("</section>"))
print("unclosed tables:", text.count("<table") - text.count("</table>"))
