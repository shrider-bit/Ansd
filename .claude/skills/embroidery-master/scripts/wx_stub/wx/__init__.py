"""Headless stand-in for wxPython so Ink/Stitch's non-GUI extensions can load without a display.
Every attribute resolves to an inert placeholder; nothing is drawn. Only for running Ink/Stitch
extensions from source in a container where wxPython has no wheel."""
import importlib.abc, importlib.machinery, sys, types


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith('__'):
            raise AttributeError(name)
        return _Dummy()


class _Dummy(metaclass=_Meta):
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return _Dummy()
    def __getattr__(self, name):
        if name.startswith('__'):
            raise AttributeError(name)
        return _Dummy()
    def __or__(self, other): return self
    __ror__ = __and__ = __rand__ = __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = __or__
    def __iter__(self): return iter((_Dummy(), _Dummy()))
    def __bool__(self): return False
    def __int__(self): return 0
    def __index__(self): return 0
    def __float__(self): return 0.0
    def __lt__(self, other): return False
    __le__ = __gt__ = __ge__ = __lt__
    def __hash__(self): return id(self)
    def __eq__(self, other): return self is other


def _attach_getattr(mod):
    cache = {}
    def __getattr__(name):
        if name.startswith('__'):
            raise AttributeError(name)
        if name not in cache:
            cache[name] = type(name, (_Dummy,), {}) if name[:1].isupper() and not name.isupper() else _Dummy()
        return cache[name]
    mod.__getattr__ = __getattr__


class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        if name.startswith('wx.'):
            return importlib.machinery.ModuleSpec(name, self, is_package=True)
        return None
    def create_module(self, spec):
        m = types.ModuleType(spec.name)
        m.__path__ = []
        _attach_getattr(m)
        return m
    def exec_module(self, module): pass


sys.meta_path.insert(0, _Finder())
_attach_getattr(sys.modules[__name__])
VERSION = (4, 2, 1, '', '')
VERSION_STRING = '4.2.1'
