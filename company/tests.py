from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Department, Employee

User = get_user_model()


class CompanyTestCase(APITestCase):
    """Shared data: two departments, an admin, and one employee in each."""

    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_superuser(
            username='root', email='root@example.com', password='Str0ng-Pass-9271'
        )
        cls.engineering = Department.objects.create(name='Engineering')
        cls.sales = Department.objects.create(name='Sales')

        cls.eng_user = User.objects.create_user(username='eng', password='Str0ng-Pass-9271')
        cls.eng_employee = Employee.objects.create(
            name='Eng Employee',
            email='eng@example.com',
            department=cls.engineering,
            user=cls.eng_user,
            role=Employee.Role.EMPLOYEE,
            created_by=cls.superuser,
        )
        cls.sales_user = User.objects.create_user(username='sales', password='Str0ng-Pass-9271')
        cls.sales_employee = Employee.objects.create(
            name='Sales Employee',
            email='sales@example.com',
            department=cls.sales,
            user=cls.sales_user,
            role=Employee.Role.EMPLOYEE,
            created_by=cls.superuser,
        )

    def login(self, user):
        self.client.force_authenticate(user=user)


class DepartmentAdminTests(CompanyTestCase):
    def setUp(self):
        self.login(self.superuser)

    def test_admin_lists_all_departments(self):
        response = self.client.get(reverse('department_list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual({d['name'] for d in response.data}, {'Engineering', 'Sales'})

    def test_admin_creates_department(self):
        response = self.client.post(reverse('department_list'), {'name': 'HR'})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Department.objects.filter(name='HR').exists())

    def test_admin_updates_department(self):
        url = reverse('department_detail', args=[self.sales.pk])
        response = self.client.patch(url, {'name': 'Sales and Marketing'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.sales.refresh_from_db()
        self.assertEqual(self.sales.name, 'Sales and Marketing')

    def test_admin_deletes_department(self):
        empty = Department.objects.create(name='Empty')
        response = self.client.delete(reverse('department_detail', args=[empty.pk]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Department.objects.filter(pk=empty.pk).exists())

    def test_department_requires_a_name(self):
        response = self.client.post(reverse('department_list'), {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_department_is_404(self):
        response = self.client.get(reverse('department_detail', args=[9999]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class DepartmentPermissionTests(CompanyTestCase):
    def test_unauthenticated_is_401(self):
        response = self.client.get(reverse('department_list'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_employee_sees_only_own_department_in_list(self):
        self.login(self.eng_user)
        response = self.client.get(reverse('department_list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([d['name'] for d in response.data], ['Engineering'])

    def test_employee_can_read_own_department(self):
        self.login(self.eng_user)
        response = self.client.get(reverse('department_detail', args=[self.engineering.pk]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_employee_cannot_read_other_department(self):
        self.login(self.eng_user)
        response = self.client.get(reverse('department_detail', args=[self.sales.pk]))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_create_department(self):
        self.login(self.eng_user)
        response = self.client.post(reverse('department_list'), {'name': 'HR'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_update_own_department(self):
        self.login(self.eng_user)
        url = reverse('department_detail', args=[self.engineering.pk])
        response = self.client.patch(url, {'name': 'Hacked'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.engineering.refresh_from_db()
        self.assertEqual(self.engineering.name, 'Engineering')

    def test_employee_cannot_delete_own_department(self):
        self.login(self.eng_user)
        response = self.client.delete(reverse('department_detail', args=[self.engineering.pk]))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Department.objects.filter(pk=self.engineering.pk).exists())

    def test_user_without_employee_profile_gets_403(self):
        stranger = User.objects.create_user(username='stranger', password='Str0ng-Pass-9271')
        self.login(stranger)
        response = self.client.get(reverse('department_list'))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_with_admin_role_has_full_access(self):
        self.eng_employee.role = Employee.Role.ADMIN
        self.eng_employee.save()
        self.login(self.eng_user)
        listing = self.client.get(reverse('department_list'))
        self.assertEqual(len(listing.data), 2)
        created = self.client.post(reverse('department_list'), {'name': 'HR'})
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)


class EmployeeAdminTests(CompanyTestCase):
    def setUp(self):
        self.login(self.superuser)

    def employee_payload(self, **overrides):
        data = {
            'name': 'New Person',
            'email': 'new@example.com',
            'department': self.engineering.pk,
        }
        data.update(overrides)
        return data

    def test_admin_lists_all_employees(self):
        response = self.client.get(reverse('employee_list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

    def test_list_includes_department_name(self):
        response = self.client.get(reverse('employee_list'))
        names = {e['department_name'] for e in response.data}
        self.assertEqual(names, {'Engineering', 'Sales'})

    def test_admin_creates_employee_and_created_by_is_the_logged_in_user(self):
        response = self.client.post(reverse('employee_list'), self.employee_payload())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        employee = Employee.objects.get(email='new@example.com')
        self.assertEqual(employee.created_by, self.superuser)
        self.assertEqual(employee.role, Employee.Role.EMPLOYEE)

    def test_client_cannot_choose_created_by(self):
        other = User.objects.create_user(username='other', password='Str0ng-Pass-9271')
        payload = self.employee_payload(created_by=other.pk)
        self.client.post(reverse('employee_list'), payload)
        employee = Employee.objects.get(email='new@example.com')
        self.assertEqual(employee.created_by, self.superuser)

    def test_duplicate_email_is_rejected_case_insensitively(self):
        response = self.client.post(
            reverse('employee_list'), self.employee_payload(email='ENG@example.com')
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)

    def test_employee_can_keep_own_email_on_update(self):
        url = reverse('employee_detail', args=[self.eng_employee.pk])
        response = self.client.patch(url, {'name': 'Renamed', 'email': 'eng@example.com'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.eng_employee.refresh_from_db()
        self.assertEqual(self.eng_employee.name, 'Renamed')

    def test_update_cannot_take_another_employees_email(self):
        url = reverse('employee_detail', args=[self.eng_employee.pk])
        response = self.client.patch(url, {'email': 'sales@example.com'})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_email_is_rejected(self):
        response = self.client.post(
            reverse('employee_list'), self.employee_payload(email='not-an-email')
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_department_is_rejected(self):
        response = self.client.post(
            reverse('employee_list'), self.employee_payload(department=9999)
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_can_set_role_and_user(self):
        new_user = User.objects.create_user(username='newbie', password='Str0ng-Pass-9271')
        response = self.client.post(
            reverse('employee_list'),
            self.employee_payload(user=new_user.pk, role='admin'),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['role'], 'admin')
        self.assertEqual(response.data['user'], new_user.pk)

    def test_admin_deletes_employee(self):
        response = self.client.delete(reverse('employee_detail', args=[self.eng_employee.pk]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_filter_by_department(self):
        response = self.client.get(reverse('employee_list'), {'department': self.sales.pk})
        self.assertEqual([e['email'] for e in response.data], ['sales@example.com'])

    def test_empty_department_filter_means_no_filter(self):
        response = self.client.get(reverse('employee_list'), {'department': ''})
        self.assertEqual(len(response.data), 2)

    def test_department_filter_must_be_an_integer(self):
        response = self.client.get(reverse('employee_list'), {'department': 'abc'})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class EmployeePermissionTests(CompanyTestCase):
    def test_unauthenticated_is_401(self):
        response = self.client.get(reverse('employee_list'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_employee_sees_only_own_department_employees(self):
        self.login(self.eng_user)
        response = self.client.get(reverse('employee_list'))
        self.assertEqual([e['email'] for e in response.data], ['eng@example.com'])

    def test_employee_filter_cannot_reveal_other_departments(self):
        self.login(self.eng_user)
        response = self.client.get(reverse('employee_list'), {'department': self.sales.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    def test_employee_can_read_colleague_in_same_department(self):
        colleague = Employee.objects.create(
            name='Colleague',
            email='colleague@example.com',
            department=self.engineering,
            created_by=self.superuser,
        )
        self.login(self.eng_user)
        response = self.client.get(reverse('employee_detail', args=[colleague.pk]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_employee_cannot_read_employee_of_other_department(self):
        self.login(self.eng_user)
        response = self.client.get(reverse('employee_detail', args=[self.sales_employee.pk]))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_create_employee(self):
        self.login(self.eng_user)
        response = self.client.post(
            reverse('employee_list'),
            {'name': 'X', 'email': 'x@example.com', 'department': self.engineering.pk},
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_update_themselves(self):
        self.login(self.eng_user)
        url = reverse('employee_detail', args=[self.eng_employee.pk])
        response = self.client.patch(url, {'role': 'admin'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.eng_employee.refresh_from_db()
        self.assertEqual(self.eng_employee.role, Employee.Role.EMPLOYEE)

    def test_employee_cannot_delete_anyone(self):
        self.login(self.eng_user)
        response = self.client.delete(reverse('employee_detail', args=[self.eng_employee.pk]))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Employee.objects.filter(pk=self.eng_employee.pk).exists())


class ModelTests(CompanyTestCase):
    def test_string_representations(self):
        self.assertEqual(str(self.engineering), 'Engineering')
        self.assertEqual(str(self.eng_employee), 'Eng Employee')

    def test_new_employee_defaults_to_employee_role(self):
        employee = Employee.objects.create(
            name='Default', email='default@example.com',
            department=self.sales, created_by=self.superuser,
        )
        self.assertEqual(employee.role, Employee.Role.EMPLOYEE)
        self.assertIsNone(employee.user)

    def test_deleting_a_user_keeps_the_employee(self):
        self.sales_user.delete()
        self.sales_employee.refresh_from_db()
        self.assertIsNone(self.sales_employee.user)

    def test_deleting_a_department_deletes_its_employees(self):
        self.sales.delete()
        self.assertFalse(Employee.objects.filter(pk=self.sales_employee.pk).exists())


class SearchOrderingPaginationTests(CompanyTestCase):
    """Extra list features: ?search=, ?ordering=, ?page=, ?page_size=."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # 12 more employees in Engineering: Person 01 ... Person 12.
        for number in range(1, 13):
            Employee.objects.create(
                name=f'Person {number:02d}',
                email=f'person{number:02d}@example.com',
                department=cls.engineering,
                created_by=cls.superuser,
            )

    def setUp(self):
        self.login(self.superuser)
        self.url = reverse('employee_list')

    # --- pagination is opt-in ---

    def test_without_page_the_response_is_a_plain_list(self):
        response = self.client.get(self.url)
        self.assertIsInstance(response.data, list)
        self.assertEqual(len(response.data), 14)

    def test_page_turns_pagination_on(self):
        response = self.client.get(self.url, {'page': 1})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 14)
        self.assertEqual(len(response.data['results']), 10)
        self.assertIsNotNone(response.data['next'])
        self.assertIsNone(response.data['previous'])

    def test_second_page_has_the_rest(self):
        response = self.client.get(self.url, {'page': 2})
        self.assertEqual(len(response.data['results']), 4)
        self.assertIsNone(response.data['next'])

    def test_page_size_changes_the_page_length(self):
        response = self.client.get(self.url, {'page': 1, 'page_size': 5})
        self.assertEqual(len(response.data['results']), 5)

    def test_page_size_alone_also_turns_pagination_on(self):
        response = self.client.get(self.url, {'page_size': 3})
        self.assertEqual(response.data['count'], 14)
        self.assertEqual(len(response.data['results']), 3)

    def test_page_size_is_capped(self):
        response = self.client.get(self.url, {'page': 1, 'page_size': 1000})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 14)

    def test_page_out_of_range_is_404(self):
        response = self.client.get(self.url, {'page': 99})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_pagination_works_on_departments_too(self):
        response = self.client.get(reverse('department_list'), {'page': 1})
        self.assertEqual(response.data['count'], 2)

    def test_pagination_keeps_the_permission_filter(self):
        self.login(self.eng_user)
        response = self.client.get(self.url, {'page': 1, 'page_size': 100})
        self.assertEqual(response.data['count'], 13)
        emails = {e['email'] for e in response.data['results']}
        self.assertNotIn('sales@example.com', emails)

    # --- search ---

    def test_search_by_name(self):
        response = self.client.get(self.url, {'search': 'Person 07'})
        self.assertEqual([e['email'] for e in response.data], ['person07@example.com'])

    def test_search_is_case_insensitive(self):
        response = self.client.get(self.url, {'search': 'SALES EMPLOYEE'})
        self.assertEqual([e['email'] for e in response.data], ['sales@example.com'])

    def test_search_by_email(self):
        response = self.client.get(self.url, {'search': 'person12@'})
        self.assertEqual(len(response.data), 1)

    def test_search_by_department_name(self):
        response = self.client.get(self.url, {'search': 'Sales'})
        self.assertEqual([e['email'] for e in response.data], ['sales@example.com'])

    def test_search_with_no_match_is_an_empty_list(self):
        response = self.client.get(self.url, {'search': 'zzzz'})
        self.assertEqual(response.data, [])

    def test_search_cannot_reveal_other_departments(self):
        self.login(self.eng_user)
        response = self.client.get(self.url, {'search': 'Sales'})
        self.assertEqual(response.data, [])

    def test_search_departments(self):
        response = self.client.get(reverse('department_list'), {'search': 'eng'})
        self.assertEqual([d['name'] for d in response.data], ['Engineering'])

    def test_search_and_department_filter_work_together(self):
        response = self.client.get(
            self.url, {'search': 'Person', 'department': self.engineering.pk}
        )
        self.assertEqual(len(response.data), 12)

    # --- ordering ---

    def test_default_order_is_by_id(self):
        ids = [e['id'] for e in self.client.get(self.url).data]
        self.assertEqual(ids, sorted(ids))

    def test_order_by_name_descending(self):
        names = [e['name'] for e in self.client.get(self.url, {'ordering': '-name'}).data]
        self.assertEqual(names, sorted(names, reverse=True))

    def test_order_by_name_ascending(self):
        names = [e['name'] for e in self.client.get(self.url, {'ordering': 'name'}).data]
        self.assertEqual(names, sorted(names))

    def test_ordering_by_a_field_that_is_not_allowed_is_ignored(self):
        response = self.client.get(self.url, {'ordering': 'created_by'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [e['id'] for e in response.data]
        self.assertEqual(ids, sorted(ids))

    def test_ordering_and_pagination_together(self):
        response = self.client.get(
            self.url, {'ordering': '-name', 'page': 1, 'page_size': 2}
        )
        names = [e['name'] for e in response.data['results']]
        self.assertEqual(names, ['Sales Employee', 'Person 12'])
