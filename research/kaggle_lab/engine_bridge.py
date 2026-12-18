"""Local experimental bridge. Never shipped to Kaggle or exposed over a network."""
import importlib.util
from decimal import Decimal
from pathlib import Path


def dispatch(request):
    if not isinstance(request, dict) or set(request) != {"operation", "arguments"}:
        raise ValueError("Invalid request")
    if request["operation"] != "concrete_volume": raise ValueError("Engine not allowed")
    args=request["arguments"]
    if not isinstance(args,dict) or set(args) != {"area_m2", "thickness_cm", "extra_percent"}:
        raise ValueError("Invalid arguments")
    for key, value in args.items():
        if isinstance(value,bool) or not isinstance(value,(str,int,float)):
            raise ValueError("Invalid numeric type")
        x=Decimal(str(value))
        if not x.is_finite() or x < 0 or x > 100000000:
            raise ValueError("Invalid numeric bounds")
        if key != "extra_percent" and x == 0: raise ValueError("Invalid dimensions")
    path=Path(__file__).resolve().parents[2]/"server"/"compute.py"
    spec=importlib.util.spec_from_file_location("aurora_kaggle_existing_compute",path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module.concrete_volume(**args)
