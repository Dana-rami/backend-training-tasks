from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()

STRONG_PASSWORD = 'Str0ng-Pass-9271'


class RegisterTests(APITestCase):
    url = reverse('auth_register')

    def payload(self, **overrides):
        data = {
            'username': 'sara',
            'email': 'sara@example.com',
            'phone_number': '0599000000',
            'password': STRONG_PASSWORD,
        }
        data.update(overrides)
        return data

    def test_register_creates_user(self):
        response = self.client.post(self.url, self.payload())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(User.objects.filter(username='sara').exists())

    def test_register_hashes_password_and_never_returns_it(self):
        response = self.client.post(self.url, self.payload())
        self.assertNotIn('password', response.data)
        user = User.objects.get(username='sara')
        self.assertNotEqual(user.password, STRONG_PASSWORD)
        self.assertTrue(user.check_password(STRONG_PASSWORD))

    def test_register_rejects_weak_password(self):
        response = self.client.post(self.url, self.payload(password='123'))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', response.data)
        self.assertFalse(User.objects.filter(username='sara').exists())

    def test_register_rejects_password_similar_to_username(self):
        response = self.client.post(self.url, self.payload(password='sarasara'))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_rejects_duplicate_username(self):
        self.client.post(self.url, self.payload())
        response = self.client.post(self.url, self.payload(email='other@example.com'))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_requires_username_and_password(self):
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class LoginTests(APITestCase):
    login_url = reverse('auth_login')
    refresh_url = reverse('auth_refresh')

    def setUp(self):
        User.objects.create_user(username='sara', password=STRONG_PASSWORD)

    def test_login_returns_access_and_refresh_tokens(self):
        response = self.client.post(
            self.login_url, {'username': 'sara', 'password': STRONG_PASSWORD}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_login_with_wrong_password_fails(self):
        response = self.client.post(
            self.login_url, {'username': 'sara', 'password': 'wrong-password'}
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_with_unknown_user_fails(self):
        response = self.client.post(
            self.login_url, {'username': 'nobody', 'password': STRONG_PASSWORD}
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_token_gives_new_access_token(self):
        tokens = self.client.post(
            self.login_url, {'username': 'sara', 'password': STRONG_PASSWORD}
        ).data
        response = self.client.post(self.refresh_url, {'refresh': tokens['refresh']})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)

    def test_access_token_opens_a_protected_endpoint(self):
        tokens = self.client.post(
            self.login_url, {'username': 'sara', 'password': STRONG_PASSWORD}
        ).data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        # sara has no Employee profile and is not an admin, so she gets 403
        # (not 401): the token itself was accepted.
        response = self.client.get(reverse('department_list'))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_protected_endpoint_without_token_is_401(self):
        response = self.client.get(reverse('department_list'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_protected_endpoint_with_bad_token_is_401(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer not-a-real-token')
        response = self.client.get(reverse('department_list'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
