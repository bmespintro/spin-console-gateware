"""Adds a list of all cocotb tests to the end of pytest's report.

pytest itself only sees one test per module. The rest comes from the result file that cocotb
writes for each module, and the descriptions are the first lines of the tests' docstrings.
"""

import ast
from pathlib import Path
from xml.etree import ElementTree


def pytest_terminal_summary(terminalreporter):
    out = terminalreporter
    # the modules with a failure come last, so that they are the easiest to find
    for report in out.getreports("passed") + out.getreports("failed"):
        properties = dict(report.user_properties)
        out.write_line("")
        out.write_line(properties["module"], bold=True)

        results = Path(properties["results"])
        if not results.exists():
            out.write_line("  no results, the tests didn't run (see above)", red=True)
            continue

        tests = ElementTree.parse(results).findall(".//testcase")
        if not tests:
            out.write_line("  no matching tests")
            continue

        width = max(len(test.get("name")) for test in tests)
        previous = None
        for test in tests:
            # a test with parameters is called "function/parameter=value"
            function = test.get("name").split("/")[0]
            source = Path(test.find(".//property[@name='file']").get("value"))
            description = ""
            if function != previous:
                for node in ast.parse(source.read_text()).body:
                    if isinstance(node, ast.AsyncFunctionDef) and node.name == function:
                        description = (ast.get_docstring(node) or "").split("\n")[0]
            previous = function

            failure = test.find("failure")
            if failure is None:
                failure = test.find("error")
            if failure is not None:
                out.write("  FAIL", red=True)
            elif test.find("skipped") is not None:
                out.write("  SKIP", yellow=True)
            else:
                out.write("  PASS", green=True)
            out.write_line(f"  {test.get('name'):{width}}  {description}".rstrip())
            if failure is not None:
                # a timeout has no message, only a type
                message = failure.get("message") or failure.get("type")
                out.write_line(f"        {message.splitlines()[0]}", red=True)
