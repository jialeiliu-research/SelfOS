"""Reject nightly browser jobs that passed only through missing-dependency skips."""
import json
import sys
from xml.etree import ElementTree


def check(path):
    root = ElementTree.parse(path).getroot()
    cases = list(root.iter('testcase'))
    skipped = sum(case.find('skipped') is not None for case in cases)
    failed = sum(case.find('failure') is not None or case.find('error') is not None for case in cases)
    executed = len(cases) - skipped
    if not executed or skipped or failed:
        raise ValueError(f'Native browser coverage incomplete: {executed} executed, {skipped} skipped, {failed} failed')
    return {'executed': executed, 'skipped': skipped, 'failed': failed}


if __name__ == '__main__':
    try:
        print(json.dumps(check(sys.argv[1])))
    except (ValueError, OSError, ElementTree.ParseError) as error:
        raise SystemExit(str(error)) from error
