"""Auditable tiers based on explicit selectors and fixture dependencies."""
import ast
import hashlib
import inspect
import json
from functools import lru_cache
from pathlib import Path
import textwrap

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = Path(__file__).with_name('tier_registry.json')

class UnclassifiedHeavyTest(ValueError):
    pass


def stable_parameter_id(value, argname):
    if not isinstance(value, (str, bytes)) or len(value) <= 100:
        return None
    kind = 'text' if isinstance(value, str) else 'bytes'
    payload = value.encode('utf-8', errors='surrogatepass') if isinstance(value, str) else value
    return argname + '-' + kind + '-' + hashlib.sha256(payload).hexdigest()


def describe_identity(identity):
    if len(identity) <= 200:
        return identity
    return identity.split('[', 1)[0] + '[node sha256=' + hashlib.sha256(identity.encode('utf-8', errors='surrogatepass')).hexdigest() + ']'

def unwrap(function):
    if hasattr(function, '_get_wrapped_function'):
        function = function._get_wrapped_function()
    function = inspect.unwrap(function)
    return function.__func__ if inspect.ismethod(function) else function

@lru_cache(maxsize=None)
def selector(function):
    function = unwrap(function)
    return Path(inspect.getsourcefile(function)).resolve().relative_to(ROOT).as_posix() + '::' + function.__qualname__

@lru_cache(maxsize=None)
def is_test_callable(function):
    source = inspect.getsourcefile(unwrap(function))
    return bool(source and Path(source).resolve().is_relative_to(ROOT / 'tests'))

@lru_cache(maxsize=1)
def registry():
    entries = json.loads(REGISTRY_PATH.read_text(encoding='utf-8'))
    if not isinstance(entries, dict):
        raise ValueError('Invalid tier registry: expected a selector mapping')
    for identity, entry in entries.items():
        if (not isinstance(identity, str) or not identity.startswith('tests/') or '::' not in identity
                or not isinstance(entry, dict) or set(entry) != {'tier', 'reason'}
                or entry['tier'] not in ('fast', 'integration', 'browser')
                or not isinstance(entry['reason'], str) or not entry['reason'].strip()):
            raise ValueError('Invalid tier registry entry: ' + str(identity))
    return entries

def executable_nodes(tree):
    # Nested definitions execute only when called.
    for node in ast.iter_child_nodes(tree):
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            yield from executable_nodes(node)

@lru_cache(maxsize=None)
def module_tree(path):
    return ast.parse(Path(path).read_text(encoding='utf-8-sig'))

@lru_cache(maxsize=None)
def direct_evidence(function):
    function = unwrap(function)
    module = module_tree(inspect.getsourcefile(function))
    definition = next((node for node in module.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                       and node.name == function.__qualname__), None)
    if definition is None:
        definition = ast.parse(textwrap.dedent(inspect.getsource(function))).body[0]
    nodes = list(executable_nodes(definition))
    aliases, values = {}, {}
    for node in [*module.body, *nodes]:
        if isinstance(node, ast.Import):
            for alias in node.names:
                aliases[alias.asname or alias.name.split('.')[0]] = alias.name
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                aliases[alias.asname or alias.name] = (node.module or '') + '.' + alias.name
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    values[target.id] = node.value

    def name(node, seen=()):
        if isinstance(node, ast.Name):
            if node.id in values and node.id not in seen:
                resolved = name(values[node.id], (*seen, node.id))
                if resolved:
                    return resolved
            return aliases.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            return name(node.value, seen) + '.' + node.attr
        return ''

    def node_program(node, seen=()):
        if isinstance(node, ast.Constant):
            return node.value in ('node', 'node.exe')
        if isinstance(node, ast.Name) and node.id in values and node.id not in seen:
            return node_program(values[node.id], (*seen, node.id))
        return (isinstance(node, ast.Call) and name(node.func) == 'shutil.which'
                and bool(node.args) and node_program(node.args[0], seen))

    evidence, calls = set(), []
    for node in nodes:
        if not isinstance(node, ast.Call):
            continue
        target = name(node.func)
        if target.endswith('.run_chromium') or target == 'run_chromium' or target.endswith('.sync_playwright'):
            evidence.add('browser')
        if target == 'pytest.importorskip' and node.args and isinstance(node.args[0], ast.Constant):
            if str(node.args[0].value).startswith('playwright.'):
                evidence.add('browser')
        if target.endswith(('.HTTPServer', '.ThreadingHTTPServer', '.AuthManager', '.PasswordHasher')):
            evidence.add('HTTP/auth')
        if target == 'socket.create_connection':
            evidence.add('socket')
        if target in ('subprocess.run', 'subprocess.Popen', 'subprocess.check_call', 'subprocess.check_output', 'subprocess.call'):
            argv = node.args[0] if node.args else None
            if isinstance(argv, (ast.List, ast.Tuple)) and any(
                    isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                    and arg.value.startswith(('--headless', '--chromium')) for arg in argv.elts):
                evidence.add('browser')
            if not (isinstance(argv, (ast.List, ast.Tuple)) and argv.elts and node_program(argv.elts[0])):
                evidence.add('subprocess')
        if isinstance(node.func, ast.Name):
            calls.append(node.func.id)
    return frozenset(evidence), tuple(calls)

@lru_cache(maxsize=None)
def boundary_evidence(function):
    return frozenset(_boundary_evidence(unwrap(function), set()))

def _boundary_evidence(function, seen):
    function = unwrap(function)
    if function in seen:
        return set()
    seen.add(function)
    if not inspect.isfunction(function):
        return set()
    if not is_test_callable(function):
        return set()
    direct, calls = direct_evidence(function)
    evidence = set(direct)
    environment = {**function.__globals__, **inspect.getclosurevars(function).nonlocals}
    for call in calls:
        target = environment.get(call)
        if inspect.isfunction(target):
            evidence.update(_boundary_evidence(target, seen))
    return evidence

def classify(function, *, fixtures=(), explicit=()):
    functions = [unwrap(function), *(unwrap(fixture) for fixture in fixtures)]
    declared = set(explicit)
    entries = registry()
    evidence = set()
    for candidate in functions:
        identity = selector(candidate)
        if identity in entries:
            declared.add(entries[identity]['tier'])
        evidence.update(boundary_evidence(candidate))
    if 'browser' in evidence and 'browser' not in declared:
        raise UnclassifiedHeavyTest(selector(function) + ': unclassified browser boundary')
    if evidence and not declared:
        raise UnclassifiedHeavyTest(selector(function) + ': unclassified heavy boundary (' + ', '.join(sorted(evidence)) + ')')
    return 'browser' if 'browser' in declared else 'integration' if 'integration' in declared else 'fast'

def validate_inventory(baseline, current, relocations=None):
    relocations = relocations or {}
    if set(relocations) - set(baseline):
        raise ValueError('relocation source is not in baseline')
    targets = [relocations.get(identity, identity) for identity in baseline]
    if len(targets) != len(set(targets)):
        raise ValueError('relocations must be one-to-one')
    missing = [identity for identity in targets if identity not in current]
    if missing:
        raise ValueError('missing baseline cases: ' + ', '.join(map(describe_identity, missing)))
    changes = [identity for identity, tier in baseline.items() if current[relocations.get(identity, identity)] != tier]
    if changes:
        raise ValueError('baseline tier changed: ' + ', '.join(map(describe_identity, changes)))
