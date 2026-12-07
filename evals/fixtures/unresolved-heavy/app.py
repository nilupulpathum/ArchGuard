import json
import os
from collections import OrderedDict
from thirdparty.client import Client


def load() -> dict:
    return json.loads(os.environ.get("DATA", "{}"))
