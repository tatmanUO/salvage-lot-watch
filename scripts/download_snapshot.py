"""Run the existing exporter's download once, suppressing credential-bearing logs."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone


def main():
    path = Path(sys.argv[1]).resolve()
    try:
        with open(os.devnull, 'w') as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            spec = importlib.util.spec_from_file_location('existing_copart', path)
            exporter = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(exporter)
            Path(exporter.CSV_PATH).parent.mkdir(parents=True, exist_ok=True)
            exporter.download_salesdata()
        timestamp = datetime.now(timezone.utc).isoformat()
        record = {'downloaded_at': timestamp, 'csv': exporter.CSV_PATH}
        Path(exporter.CSV_PATH + '.metadata.json').write_text(json.dumps(record))
        print(json.dumps(record))
    except Exception as exc:
        # Exception messages from requests can contain the credential-bearing URL.
        code = getattr(getattr(exc, 'response', None), 'status_code', None)
        print(json.dumps({'error': 'Download failed; check SALES_DATA_URL feed authorization and connectivity.',
                          'type': type(exc).__name__, 'http_status': code}), file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    sys.exit(main())
