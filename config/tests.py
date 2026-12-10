from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase


class RequestIDMiddlewareTests(TestCase):
    """The API answers 401 without a token, which is enough to test the headers."""

    url = '/api/departments/'

    def test_response_has_a_generated_request_id(self):
        response = self.client.get(self.url)
        request_id = response['X-Request-ID']
        self.assertEqual(len(request_id), 32)

    def test_each_request_gets_a_different_id(self):
        first = self.client.get(self.url)['X-Request-ID']
        second = self.client.get(self.url)['X-Request-ID']
        self.assertNotEqual(first, second)

    def test_valid_client_request_id_is_kept(self):
        response = self.client.get(self.url, headers={'X-Request-ID': 'my-id.123_A'})
        self.assertEqual(response['X-Request-ID'], 'my-id.123_A')

    def test_invalid_client_request_id_is_replaced(self):
        response = self.client.get(self.url, headers={'X-Request-ID': 'bad id with spaces'})
        self.assertNotEqual(response['X-Request-ID'], 'bad id with spaces')
        self.assertEqual(len(response['X-Request-ID']), 32)

    def test_too_long_request_id_is_replaced(self):
        response = self.client.get(self.url, headers={'X-Request-ID': 'a' * 65})
        self.assertEqual(len(response['X-Request-ID']), 32)

    def test_request_is_logged_with_its_id(self):
        with self.assertLogs('requests', level='INFO') as logs:
            response = self.client.get(self.url, headers={'X-Request-ID': 'log-me'})
        self.assertEqual(response.status_code, 401)
        self.assertIn('[log-me] GET /api/departments/ -> 401', logs.output[0])


class HealthCheckTests(TestCase):
    def test_health_is_open_without_login(self):
        response = self.client.get('/health/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok', 'database': 'ok'})

    def test_health_reports_503_when_the_database_is_down(self):
        with patch('config.views.connection.cursor', side_effect=OperationalError('down')):
            response = self.client.get('/health/')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['database'], 'unavailable')

    def test_health_only_allows_get(self):
        response = self.client.post('/health/')
        self.assertEqual(response.status_code, 405)


class ApiDocsTests(TestCase):
    def test_schema_is_served_and_lists_the_endpoints(self):
        response = self.client.get('/api/schema/', headers={'Accept': 'application/json'})
        self.assertEqual(response.status_code, 200)
        paths = response.json()['paths']
        for path in ('/api/auth/login/', '/api/departments/', '/api/employees/{id}/'):
            self.assertIn(path, paths)

    def test_schema_describes_jwt_login(self):
        schemes = self.client.get(
            '/api/schema/', headers={'Accept': 'application/json'}
        ).json()['components']['securitySchemes']
        self.assertEqual(schemes['jwtAuth']['scheme'], 'bearer')

    def test_swagger_page_opens(self):
        response = self.client.get('/api/docs/')
        self.assertEqual(response.status_code, 200)
