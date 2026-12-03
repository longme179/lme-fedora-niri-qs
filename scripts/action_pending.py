"""JSON-line acknowledgement and projection of existing coordinator ownership.

Callers: scripts/desktop_backend.py::handle/emit (protocol publication); QML ShellState consumes actionPending/lastResult.
INVARIANT: clientSerial/acknowledged/active owner projection must stay consistent with coordinator jobs (F3 contract).
REL: qml/services/ShellState.qml::run,::backend – pending/sequence protocol; scripts/desktop_backend.py::handle,::finish_features.
"""
import json
import sys

MAX_SERIAL = 9007199254740991


def acknowledge(previous, request):
    value = request.get('clientSerial') if isinstance(request, dict) else None
    return max(previous, value) if type(value) is int and 1 <= value <= MAX_SERIAL else previous


def format_snapshot(state, catalog_error, acknowledged, active, charging):
    # snapshot() must finish its existing publication before owners are sampled.
    owners = sorted(set(active) | ({'chargeMode'} if charging else set()))
    payload = dict(state, catalogValidation={'error': catalog_error},
                   actionPending={'acknowledged': acknowledged, 'active': owners})
    return json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def emit_snapshot(state, catalog_error, acknowledged, active, charging):
    print(format_snapshot(state, catalog_error, acknowledged, active, charging), flush=True)


def emit(backend, catalog_error, *, force=True):
    """Publish one snapshot; a broken probe must not stop the shell."""
    try:
        line = format_snapshot(backend.snapshot(), catalog_error, backend.client_serial,
                               backend.feature_jobs, backend.charge_job is not None)
        if not force and getattr(backend, 'no_native_overlap', False) and line == getattr(backend, '_last_emitted_line', None):
            return False
        backend._last_emitted_line = line
        print(line, flush=True)
        return True
    except Exception as error:
        print(f"Snapshot failed: {type(error).__name__}: {error}", file=sys.stderr)
        return False


def handle_line(handle, line):
    try:
        request = json.loads(line.decode('utf-8'))
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        return {'ok': False, 'action': '', 'message': 'Invalid JSON input'}
    try:
        handle(request)
    except Exception as error:
        action = request.get('action', '') if isinstance(request, dict) else ''
        message = str(error)[:300] or type(error).__name__
        return {'ok': False, 'action': action if isinstance(action, str) else '', 'message': message}
    return None
