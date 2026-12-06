"""Runs one statement parser in a separate process: a hostile file cannot stop the server, read its secrets (the
environment is empty) or use unlimited memory. Reads the file from stdin, writes JSON to stdout."""
import io
import json
import os
import sys
from dataclasses import asdict
from datetime import date

MAX_PAGES = 200


def main() -> None:
    data, bank = sys.stdin.buffer.read(), sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        import resource

        memory = int(os.environ.get("PARSE_MEMORY_MB", "1024")) * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    except (ImportError, ValueError, OSError):
        pass  # not supported here (macOS): the time limit still holds
    try:
        import pdfplumber

        from app.parsers.registry import pick_parser

        try:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                pages = len(pdf.pages)
        except Exception as e:
            raise ValueError("файл не читается как PDF") from e
        if pages > MAX_PAGES:
            raise ValueError(f"в файле больше {MAX_PAGES} страниц")
        out = {"ok": asdict(pick_parser(data, bank)().parse(data))}
    except LookupError as e:
        out = {"error": "lookup", "message": str(e)}
    except NotImplementedError:
        out = {"error": "not_implemented"}
    except ValueError as e:
        out = {"error": "value", "message": str(e)[:300]}
    except MemoryError:
        out = {"error": "value", "message": "выписка слишком большая для разбора на этом сервере: загрузите её по частям (по месяцам)"}
    except Exception:
        out = {"error": "value", "message": "файл не удалось разобрать"}
    sys.stdout.write(json.dumps(out, default=lambda d: d.isoformat() if isinstance(d, date) else str(d)))


if __name__ == "__main__":
    main()
