# -*- coding: utf-8 -*-
import unittest
import warnings
import bottle


class TestRouteGetParams(unittest.TestCase):

    def _make_route(self, rule, callback=None):
        app = bottle.Bottle()
        if callback is None:
            callback = lambda: None
        return bottle.Route(app, rule, 'GET', callback)

    def test_static_route_returns_empty(self):
        route = self._make_route('/hello')
        self.assertEqual(route.get_params(), [])

    def test_single_param(self):
        route = self._make_route('/hello/<name>')
        self.assertEqual(route.get_params(), ['name'])

    def test_multiple_params(self):
        route = self._make_route('/users/<uid>/posts/<pid>')
        self.assertEqual(route.get_params(), ['uid', 'pid'])

    def test_typed_params(self):
        route = self._make_route('/a/<id:int>/b/<price:float>/c/<p:path>')
        self.assertEqual(route.get_params(), ['id', 'price', 'p'])

    def test_none_rule_returns_empty(self):
        route = bottle.Route(bottle.Bottle(), None, None, lambda: None)
        self.assertEqual(route.get_params(), [])


class TestRouteAsInfo(unittest.TestCase):

    def test_basic_fields(self):
        app = bottle.Bottle()

        def my_handler(name):
            return name

        route = bottle.Route(app, '/hello/<name>', 'GET', my_handler, name='greet')
        info = route.as_info()
        self.assertEqual(info.rule, '/hello/<name>')
        self.assertEqual(info.method, 'GET')
        self.assertIs(info.callback, my_handler)
        self.assertEqual(info.name, 'greet')
        self.assertEqual(info.params, ('name',))
        self.assertTrue(info.is_dynamic)
        self.assertIsNone(info.mountpoint)

    def test_static_route_not_dynamic(self):
        app = bottle.Bottle()
        route = bottle.Route(app, '/static', 'POST', lambda: None)
        info = route.as_info()
        self.assertFalse(info.is_dynamic)
        self.assertEqual(info.params, ())

    def test_callback_name_format(self):
        app = bottle.Bottle()

        def handler():
            pass

        route = bottle.Route(app, '/', 'GET', handler)
        info = route.as_info()
        self.assertIn(':', info.callback_name)
        self.assertTrue(info.callback_name.endswith(':handler'))

    def test_config_excludes_inherited(self):
        app = bottle.Bottle()
        app.config['catchall'] = False  # app-level setting
        route = bottle.Route(app, '/', 'GET', lambda: None, my_key='my_val')
        info = route.as_info()
        # Route-specific config should include my_key
        self.assertIn('my_key', info.config)
        self.assertEqual(info.config['my_key'], 'my_val')
        # Inherited/virtual keys like 'catchall' should NOT appear
        self.assertNotIn('catchall', info.config)

    def test_plugin_wrapping_preserves_original(self):
        app = bottle.Bottle()
        original = lambda: 'ok'

        def my_plugin(callback):
            def wrapper():
                return callback()
            return wrapper

        route = bottle.Route(app, '/', 'GET', original, plugins=[my_plugin])
        info = route.as_info()
        self.assertIs(info.callback, original)
        self.assertEqual(info.plugins, (my_plugin,))


class TestListRoutes(unittest.TestCase):

    def test_empty_app(self):
        app = bottle.Bottle()
        self.assertEqual(app.list_routes(), [])

    def test_single_route(self):
        app = bottle.Bottle()

        @app.route('/hello')
        def hello():
            return 'hello'

        result = app.list_routes()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].rule, '/hello')

    def test_multiple_routes_preserve_order(self):
        app = bottle.Bottle()

        @app.route('/a')
        def a():
            return 'a'

        @app.route('/b')
        def b():
            return 'b'

        @app.route('/c')
        def c():
            return 'c'

        result = app.list_routes()
        self.assertEqual(len(result), 3)
        self.assertEqual([r.rule for r in result], ['/a', '/b', '/c'])

    def test_multi_method_creates_separate_entries(self):
        app = bottle.Bottle()

        @app.route('/item', method=['GET', 'POST'])
        def item():
            return 'item'

        result = app.list_routes()
        self.assertEqual(len(result), 2)
        methods = {r.method for r in result}
        self.assertEqual(methods, {'GET', 'POST'})

    def test_filter_by_method(self):
        app = bottle.Bottle()

        @app.route('/read', method='GET')
        def read():
            return 'read'

        @app.route('/write', method='POST')
        def write():
            return 'write'

        result = app.list_routes(method='GET')
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].rule, '/read')

    def test_filter_by_method_case_insensitive(self):
        app = bottle.Bottle()

        @app.route('/read', method='GET')
        def read():
            return 'read'

        result = app.list_routes(method='get')
        self.assertEqual(len(result), 1)

    def test_filter_by_name(self):
        app = bottle.Bottle()

        @app.route('/', name='home')
        def home():
            return 'home'

        @app.route('/about')
        def about():
            return 'about'

        result = app.list_routes(name='home')
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].name, 'home')

    def test_filter_by_rule_substring(self):
        app = bottle.Bottle()

        @app.route('/api/users')
        def users():
            return 'users'

        @app.route('/api/posts')
        def posts():
            return 'posts'

        @app.route('/home')
        def home():
            return 'home'

        result = app.list_routes(rule='/api')
        self.assertEqual(len(result), 2)
        self.assertTrue(all('/api' in r.rule for r in result))

    def test_filter_combined(self):
        app = bottle.Bottle()

        @app.route('/api/users', method='GET', name='list_users')
        def users():
            return 'users'

        @app.route('/api/users', method='POST')
        def create_user():
            return 'created'

        @app.route('/api/posts', method='GET')
        def posts():
            return 'posts'

        result = app.list_routes(method='GET', rule='/api/users')
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].name, 'list_users')


class TestListRoutesMount(unittest.TestCase):

    def test_mount_app_routes_with_prefix(self):
        parent = bottle.Bottle()
        child = bottle.Bottle()

        @child.route('/hello')
        def hello():
            return 'hello'

        parent.mount('/sub/', child)
        result = parent.list_routes()
        # Mounted routes should appear with prefix
        self.assertTrue(any(r.rule.startswith('/sub/') for r in result))

    def test_mount_app_mountpoint_field(self):
        parent = bottle.Bottle()
        child = bottle.Bottle()

        @child.route('/hello')
        def hello():
            return 'hello'

        parent.mount('/sub/', child)
        result = parent.list_routes()
        mounted = [r for r in result if r.rule.startswith('/sub/')]
        self.assertTrue(len(mounted) > 0)
        self.assertEqual(mounted[0].mountpoint, '/sub/')

    def test_mount_wsgi_routes(self):
        parent = bottle.Bottle()

        def wsgi_app(environ, start_response):
            start_response('200 OK', [('Content-Type', 'text/plain')])
            return [b'ok']

        parent.mount('/wsgi', wsgi_app)
        result = parent.list_routes()
        # WSGI mount creates PROXY method routes
        proxy_routes = [r for r in result if r.method == 'PROXY']
        self.assertTrue(len(proxy_routes) > 0)

    def test_mount_wsgi_mountpoint_field(self):
        parent = bottle.Bottle()

        def wsgi_app(environ, start_response):
            start_response('200 OK', [('Content-Type', 'text/plain')])
            return [b'ok']

        parent.mount('/wsgi', wsgi_app)
        result = parent.list_routes()
        proxy_routes = [r for r in result if r.method == 'PROXY']
        for r in proxy_routes:
            self.assertEqual(r.mountpoint, '/wsgi')


class TestCheckRoutes(unittest.TestCase):

    def test_no_issues_on_clean_app(self):
        app = bottle.Bottle()

        @app.route('/a')
        def a():
            return 'a'

        @app.route('/b')
        def b():
            return 'b'

        self.assertEqual(app.check_routes(), [])

    def test_duplicate_rule_method_warns(self):
        app = bottle.Bottle()

        @app.route('/dup', method='GET')
        def first():
            return 'first'

        @app.route('/dup', method='GET')
        def second():
            return 'second'

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            issues = app.check_routes()
            self.assertTrue(len(issues) > 0)
            self.assertTrue(any('Duplicate route' in i for i in issues))
            self.assertTrue(any(issubclass(x.category, RuntimeWarning) for x in w))

    def test_same_callback_no_warning(self):
        app = bottle.Bottle()

        def handler():
            return 'ok'

        app.route('/same', method='GET', callback=handler)
        app.route('/same', method='GET', callback=handler)

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            issues = app.check_routes()
            self.assertEqual(issues, [])
            # No RuntimeWarning for same callback
            self.assertFalse(any(issubclass(x.category, RuntimeWarning) for x in w))

    def test_named_route_collision_warns(self):
        app = bottle.Bottle()

        @app.route('/a', name='shared')
        def a():
            return 'a'

        @app.route('/b', name='shared')
        def b():
            return 'b'

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            issues = app.check_routes()
            self.assertTrue(len(issues) > 0)
            self.assertTrue(any('Named route' in i for i in issues))
            self.assertTrue(any(issubclass(x.category, RuntimeWarning) for x in w))

    def test_any_method_shadowing_warns(self):
        app = bottle.Bottle()

        @app.route('/path', method='GET')
        def specific():
            return 'specific'

        @app.route('/path', method='ANY')
        def catchall():
            return 'catchall'

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            issues = app.check_routes()
            self.assertTrue(len(issues) > 0)
            self.assertTrue(any('shadowed' in i for i in issues))
            self.assertTrue(any(issubclass(x.category, RuntimeWarning) for x in w))

    def test_returns_list_of_strings(self):
        app = bottle.Bottle()

        @app.route('/a')
        def a():
            return 'a'

        issues = app.check_routes()
        self.assertIsInstance(issues, list)

    def test_warnings_emitted(self):
        app = bottle.Bottle()

        @app.route('/dup', method='GET')
        def first():
            return 'first'

        @app.route('/dup', method='GET')
        def second():
            return 'second'

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            app.check_routes()
            runtime_warnings = [x for x in w if issubclass(x.category, RuntimeWarning)]
            self.assertTrue(len(runtime_warnings) > 0)
