"""Config loading utilities."""
import yaml
import os
import re
from pathlib import Path


def load_config(path: str | Path) -> dict:
    """Load a YAML config file with environment variable substitution.

    Supports ${VAR} and ${VAR:default} syntax. An unset ${VAR} with no default
    raises KeyError (e.g. run `source ~/.research_env` first).
    """
    with open(path) as f:
        config = yaml.safe_load(f)

    def substitute(obj):
        if isinstance(obj, str):
            for match in re.findall(r'\$\{(\w+)(?::([^}]*))?\}', obj):
                var, default = match
                if var not in os.environ and not default:
                    raise KeyError(f"{var} is not set (source ~/.research_env)")
                value = os.environ.get(var, default)
                obj = obj.replace(f'${{{var}:{default}}}' if default else f'${{{var}}}', value)
            return obj
        elif isinstance(obj, dict):
            return {k: substitute(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [substitute(i) for i in obj]
        return obj
    
    return substitute(config)