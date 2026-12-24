"""Parse uploaded documents with a time and memory ceiling in the Linux container."""

import sys
import resource
import json

# Apply limits before importing document readers. This is resource isolation,
# not a security sandbox or malware scanner.
resource.setrlimit(resource.RLIMIT_CPU, (12, 13))
resource.setrlimit(resource.RLIMIT_AS, (240 * 1024**2, 240 * 1024**2))

from app.parsers import parse, InvalidDocument  # noqa: E402

try:
    result = parse(sys.argv[1], sys.stdin.buffer.read(5 * 1024**2 + 1))
    if len(result["chunks"]) > 80 and not result["sheet"]:
        raise InvalidDocument(
            "This demo accepts up to 80 text passages per file. Try a shorter document."
        )
    if sum(len(c["text"]) for c in result["chunks"]) > 150000:
        raise InvalidDocument("Try a file with less extracted text.")
    print(json.dumps(result))
except InvalidDocument as error:
    print(json.dumps({"error": str(error)}))
