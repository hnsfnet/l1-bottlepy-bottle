import functools
import unittest
import bottle
from .tools import api
from bottle import _re_flatten


class TestReFlatten(unittest.TestCase):

    def test_re_flatten(self):
        self.assertEqual(_re_flatten(r"(?:aaa)(_bbb)"), '(?:aaa)(?:_bbb)')
        self.assertEqual(_re_flatten(r"(aaa)(_bbb)"), '(?:aaa)(?:_bbb)')
        self.assertEqual(_re_flatten(r"aaa)(_bbb)"), 'aaa)(?:_bbb)')
        self.assertEqual(_re_flatten(r"aaa(_bbb)"), 'aaa(?:_bbb)')
        self.assertEqual(_re_flatten(r"aaa_bbb"), 'aaa_bbb')


class TestRoute(unittest.TestCase):

    @api('0.12')
    def test_callback_inspection(self):
        def x(a, b): pass
        def d(f):
            @functools.wraps(f)
            def w():
                return f()
            return w
        route = bottle.Route(bottle.Bottle(), None, None, d(x))
        self.assertEqual(route.get_undecorated_callback(), x)
        self.assertEqual(set(route.get_callback_args()), set(['a', 'b']))

        def d2(foo):
            def d(f):
                @functools.wraps(f)
                def w():
                    return f()
                return w
            return d

        route = bottle.Route(bottle.Bottle(), None, None, d2('foo')(x))
        self.assertEqual(route.get_undecorated_callback(), x)
        self.assertEqual(set(route.get_callback_args()), set(['a', 'b']))

    def test_callback_inspection_multiple_args(self):
        # decorator with argument, modifying kwargs
        def d2(f="1"):
            def d(fn):
                @functools.wraps(fn)
                def w(*args, **kwargs):
                    # modification of kwargs WITH the decorator argument
                    # is necessary requirement for the error
                    kwargs["a"] = f
                    return fn(*args, **kwargs)
                return w
            return d

        @d2(f='foo')
        def x(a, b):
            return

        route = bottle.Route(bottle.Bottle(), None, None, x)

        # triggers the "TypeError: 'foo' is not a Python function"
        self.assertEqual(set(route.get_callback_args()), set(['a', 'b']))

    def test_callback_inspection_newsig(self):
        env = {}
        eval(compile('def foo(a, *, b=5): pass', '<foo>', 'exec'), env, env)
        route = bottle.Route(bottle.Bottle(), None, None, env['foo'])
        self.assertEqual(set(route.get_callback_args()), set(['a', 'b']))

    def test_unwrap_wrapped(self):
        import functools
        def func(): pass
        @functools.wraps(func)
        def wrapped():
            return func()

        route = bottle.Route(bottle.Bottle(), None, None, wrapped)
        self.assertEqual(route.get_undecorated_callback(), func)

    @api("0.12", "0.14")
    def test_unwrap_closure(self):
        def func(): pass
        wrapped = _null_decorator(func, update_wrapper=False)
        route = bottle.Route(bottle.Bottle(), None, None, wrapped)
        self.assertEqual(route.get_undecorated_callback(), func)

    # @api("0.15")
    # def test_not_unwrap_closure(self):
    #     def other(): pass
    #     def func():
    #         return other()
    #     route = bottle.Route(bottle.Bottle(), None, None, func)
    #     self.assertEqual(route.get_undecorated_callback(), func)

    @api("0.13", "0.14")
    def test_unwrap_closure_callable(self):
        class Foo:
            def __call__(self): pass

        func = Foo()
        wrapped = _null_decorator(func, update_wrapper=False)
        route = bottle.Route(bottle.Bottle(), None, None, wrapped)
        self.assertEqual(route.get_undecorated_callback(), func)
        repr(route) # Raised cause cb has no '__name__'

    def test_unwrap_method(self):
        def func(self): pass

        class Foo:
            test = _null_decorator(func)

        wrapped = Foo().test
        route = bottle.Route(bottle.Bottle(), None, None, wrapped)
        self.assertEqual(route.get_undecorated_callback(), func)


def _null_decorator(func, update_wrapper=True):
    def wrapper():
        return func()
    if update_wrapper:
        functools.update_wrapper(wrapper, func)
    return wrapper


class TestRouteIntrospection(unittest.TestCase):
    """ Tests for :meth:`Bottle.inspect_routes` and
        :meth:`Bottle.find_route_conflicts` (route self-check). """

    def setUp(self):
        self.app = bottle.Bottle()

    def info_for(self, rule, method='GET'):
        for info in self.app.inspect_routes():
            if info.rule == rule and info.method == method:
                return info
        self.fail('No RouteInfo for %s %s' % (method, rule))

    def test_inspect_returns_route_info(self):
        @self.app.route('/')
        def home(): pass

        infos = self.app.inspect_routes()
        self.assertEqual(len(infos), 1)
        self.assertIsInstance(infos[0], bottle.RouteInfo)

    def test_inspect_basic_metadata(self):
        @self.app.route('/contact')
        def contact(): pass

        info = self.info_for('/contact')
        self.assertEqual(info.rule, '/contact')
        self.assertEqual(info.method, 'GET')
        self.assertIsNone(info.name)
        self.assertEqual(info.callback_name, 'contact')
        self.assertEqual(info.callback_module, contact.__module__)
        self.assertFalse(info.is_dynamic)
        self.assertFalse(info.is_mount)
        self.assertEqual(info.params, [])

    def test_inspect_keeps_registration_order(self):
        @self.app.route('/a')
        def a(): pass
        @self.app.route('/b')
        def b(): pass
        @self.app.route('/c')
        def c(): pass

        rules = [i.rule for i in self.app.inspect_routes()]
        self.assertEqual(rules, ['/a', '/b', '/c'])

    def test_inspect_dynamic_params_with_filter(self):
        @self.app.route('/users/<id:int>')
        def user(id): pass

        info = self.info_for('/users/<id:int>')
        self.assertTrue(info.is_dynamic)
        self.assertEqual(info.params,
                         [{'name': 'id', 'filter': 'int', 'config': None}])

    def test_inspect_path_filter_and_multiple_params(self):
        @self.app.route('/<group>/files/<name:path>')
        def files(group, name): pass

        info = self.info_for('/<group>/files/<name:path>')
        self.assertTrue(info.is_dynamic)
        names = [p['name'] for p in info.params]
        filters = [p['filter'] for p in info.params]
        self.assertEqual(names, ['group', 'name'])
        self.assertEqual(filters, ['default', 'path'])

    def test_inspect_anonymous_wildcard(self):
        @self.app.route('/img/<:re:.*>')
        def img(): pass

        info = self.info_for('/img/<:re:.*>')
        self.assertTrue(info.is_dynamic)
        self.assertEqual(len(info.params), 1)
        self.assertIsNone(info.params[0]['name'])
        self.assertEqual(info.params[0]['filter'], 're')

    def test_inspect_multiple_methods(self):
        @self.app.route('/res', method=['GET', 'POST', 'PUT'])
        def res(): pass

        methods = sorted(i.method for i in self.app.inspect_routes()
                         if i.rule == '/res')
        self.assertEqual(methods, ['GET', 'POST', 'PUT'])

    def test_inspect_named_route(self):
        @self.app.route('/p/<id>', name='profile')
        def profile(id): pass

        info = self.info_for('/p/<id>')
        self.assertEqual(info.name, 'profile')

    def test_inspect_lists_effective_plugins(self):
        class NamedPlugin:
            name = 'audit'
            api = 2
            def apply(self, callback, route):
                return callback

        self.app.install(NamedPlugin())

        @self.app.route('/with-plugin')
        def withp(): pass

        @self.app.route('/no-plugin', skip=['audit'])
        def nop(): pass

        self.assertIn('audit', self.info_for('/with-plugin').plugins)
        self.assertNotIn('audit', self.info_for('/no-plugin').plugins)

    def test_as_dict_is_serializable(self):
        import json

        @self.app.route('/users/<id:int>', method='POST', name='user')
        def user(id): pass

        data = self.info_for('/users/<id:int>', 'POST').as_dict()
        # Round-trips through JSON without error.
        restored = json.loads(json.dumps(data))
        self.assertEqual(restored['rule'], '/users/<id:int>')
        self.assertEqual(restored['method'], 'POST')
        self.assertEqual(restored['name'], 'user')
        self.assertEqual(restored['callback'], 'user')
        self.assertTrue(restored['dynamic'])
        self.assertEqual(restored['params'],
                         [{'name': 'id', 'filter': 'int', 'config': None}])

    def test_inspect_mounted_bottle_child(self):
        child = bottle.Bottle()

        @child.route('/ping')
        def ping(): pass

        self.app.mount('/api/', child)

        # The child route is a real, reachable route under the prefix and is
        # not reported as a mount-point.
        info = self.info_for('/api/ping')
        self.assertFalse(info.is_mount)
        self.assertEqual(info.callback_name, 'ping')

    def test_inspect_wsgi_mount(self):
        def wsgi_app(environ, start_response): pass

        self.app.mount('/legacy/', wsgi_app)

        mounts = [i for i in self.app.inspect_routes() if i.is_mount]
        self.assertTrue(mounts)
        self.assertTrue(all(m.mount_prefix == '/legacy/' for m in mounts))
        self.assertTrue(all(m.method == 'PROXY' for m in mounts))

    def test_no_conflicts_on_clean_app(self):
        @self.app.route('/a')
        def a(): pass
        @self.app.route('/b/<x>')
        def b(x): pass
        @self.app.route('/a', method='POST')
        def a_post(): pass

        self.assertEqual(self.app.find_route_conflicts(), [])

    def test_conflict_duplicate_rule(self):
        @self.app.route('/dup')
        def first(): pass
        @self.app.route('/dup')
        def second(): pass

        conflicts = self.app.find_route_conflicts()
        self.assertEqual(len(conflicts), 1)
        c = conflicts[0]
        self.assertIsInstance(c, bottle.RouteConflict)
        self.assertEqual(c.kind, 'duplicate')
        self.assertEqual(c.method, 'GET')
        self.assertEqual(len(c.routes), 2)
        # Last registration wins; the first one is shadowed.
        self.assertEqual(c.effective.callback_name, 'second')
        self.assertEqual([r.callback_name for r in c.shadowed], ['first'])
        self.assertIn('/dup', c.message)

    def test_conflict_shadowed_by_same_pattern(self):
        @self.app.route('/x/<a>')
        def xa(a): pass
        @self.app.route('/x/<b>')
        def xb(b): pass

        conflicts = self.app.find_route_conflicts()
        self.assertEqual(len(conflicts), 1)
        c = conflicts[0]
        self.assertEqual(c.kind, 'shadowed')
        self.assertEqual(c.effective.rule, '/x/<b>')
        self.assertEqual([r.rule for r in c.shadowed], ['/x/<a>'])

    def test_conflict_ignores_different_methods(self):
        @self.app.route('/same', method='GET')
        def g(): pass
        @self.app.route('/same', method='POST')
        def p(): pass

        self.assertEqual(self.app.find_route_conflicts(), [])

    def test_conflict_string_is_message(self):
        @self.app.route('/dup')
        def first(): pass
        @self.app.route('/dup')
        def second(): pass

        c = self.app.find_route_conflicts()[0]
        self.assertEqual(str(c), c.message)
        self.assertTrue(c.message)
