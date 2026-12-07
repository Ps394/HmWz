"""Focused tests for controlled dashboard operations."""

from __future__ import annotations

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import ServiceAction
from .service import run_service_action


class ServiceActionTests(TestCase):
    """Validate authorization and audit behavior."""

    def setUp(self) -> None:
        """Create a staff user without service-control permission."""
        self.user = get_user_model().objects.create_user(
            username="operator",
            password="temporary-test-password",
            is_staff=True,
        )
        self.client.force_login(self.user)

    def test_non_allowlisted_action_does_not_invoke_systemctl(self) -> None:
        with patch("operations.service.subprocess.run") as command:
            result = run_service_action("remove-all")

        self.assertFalse(result.succeeded)
        command.assert_not_called()

    def test_service_action_requires_explicit_permission(self) -> None:
        response = self.client.post(
            "/service/restart/",
            {},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(ServiceAction.objects.exists())
