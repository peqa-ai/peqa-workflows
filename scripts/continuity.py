import argparse
import json
import sys


PREPARE = 120_000
LARGE = 200_000
PAUSE = 60
BLIND = ("objective", "version", "sources", "acceptance")
FULL = BLIND + ("state", "decisions", "evidence", "pending", "next_action")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def read_object():
    data = sys.stdin.buffer.read(16385)
    if len(data) > 16384:
        raise ValueError
    obj = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(obj, dict):
        raise ValueError
    return obj


def brief(blind):
    data = read_object()
    keys = BLIND if blind else FULL
    if set(data) != set(keys):
        raise ValueError
    for value in data.values():
        if not isinstance(value, str) or not value.strip() or not value.isprintable():
            raise ValueError
    if sum(len(value.split()) for value in data.values()) > 300:
        raise ValueError
    return {key: data[key].strip() for key in keys}


def count(number):
    if type(number) is not int or not 0 <= number <= 10**15:
        raise ValueError
    return number


def measurements(args):
    if not args.audit:
        return args.input_tokens, args.cached_tokens, args.repeated_calls
    if any(value is not None for value in (args.input_tokens, args.cached_tokens, args.repeated_calls)):
        raise ValueError
    report = read_object()
    if not isinstance(report["omitted"], dict):
        raise ValueError
    calls = count(report["repeated_calls"])
    last = report["last_input"]
    if report["omitted"] or last is None:
        return None, None, calls
    return count(last["total"]), count(last["cached"]), calls


def advise(args):
    total, cached, repeated = measurements(args)
    for value in (total, cached, repeated, args.idle_minutes):
        if value is not None:
            count(value)
    if cached is not None and (total is None or cached > total):
        raise ValueError
    paused = args.idle_minutes is not None and args.idle_minutes >= PAUSE
    large = total is not None and total >= LARGE
    warm = total is not None and total >= PREPARE
    if (large and args.phase_change) or (warm and paused):
        action = "consider_fresh"
    elif warm or paused or args.phase_change:
        action = "prepare"
    else:
        action = "unknown" if total is None else "continue"
    return dict(action=action, input_tokens=total,
                large_uncached_input=None if cached is None else large and cached == 0,
                check_repetitions=None if repeated is None else repeated > 0)


def main():
    parser = Parser(description="Preparar la continuidad sin modificar sesiones.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="mode", required=True)
    advice = commands.add_parser("advise", allow_abbrev=False, help="Evaluar la última llamada.")
    advice.add_argument("--audit", action="store_true", help="Leer la salida de audit.py usage por stdin.")
    for name in ("input-tokens", "cached-tokens", "idle-minutes", "repeated-calls"):
        advice.add_argument("--" + name, type=int)
    advice.add_argument("--phase-change", action="store_true")
    handoff = commands.add_parser("brief", allow_abbrev=False, help="Validar un resumen JSON por stdin.")
    handoff.add_argument("--blind", action="store_true", help="Aceptar solo los campos de una revisión ciega.")
    try:
        args = parser.parse_args()
        result = brief(args.blind) if args.mode == "brief" else advise(args)
        sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode() + b"\n")
    except (KeyError, TypeError, ValueError, OSError, RecursionError):
        print('{"error":"INVALID_CONTINUITY_INPUT"}')
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
