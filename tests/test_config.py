"""
Tests for app.config — Settings seam.

Verifies that configuration is loaded from environment variables correctly,
defaults are applied, and invalid values are rejected with clear errors.
"""

import os
from unittest.mock import patch

import pytest
from pydantic import ValidationError


class TestSettingsLoadsFromEnv:
    """Settings correctly reads all required fields from environment."""

    def test_settings_loads_from_env_vars(self):
        """All required fields populated from environment variables."""
        env = {
            "REDDIT_CLIENT_ID": "my_client_id",
            "REDDIT_CLIENT_SECRET": "my_secret",
            "REDDIT_USER_AGENT": "test-bot/1.0",
            "REDDIT_USERNAME": "bot_user",
            "REDDIT_PASSWORD": "bot_pass",
        }
        with patch.dict(os.environ, env, clear=False):
            from app.config import Settings

            settings = Settings()

        assert settings.reddit_client_id == "my_client_id"
        assert settings.reddit_client_secret == "my_secret"
        assert settings.reddit_user_agent == "test-bot/1.0"
        assert settings.reddit_username == "bot_user"
        assert settings.reddit_password == "bot_pass"

    def test_settings_applies_defaults(self):
        """Optional fields have sensible defaults when not set."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
        }
        # Remove optional keys to test defaults
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in (
                "SUBREDDITS",
                "FETCH_LIMIT",
                "CHECK_INTERVAL_MINUTES",
                "PHASH_THRESHOLD",
                "ALLOW_NSFW",
                "MEDIA_DIR",
                "DATABASE_URL",
            )
        }
        clean_env.update(env)

        with patch.dict(os.environ, clean_env, clear=True):
            from app.config import Settings

            settings = Settings()

        assert settings.fetch_limit == 50
        assert settings.check_interval_minutes == 15
        assert settings.phash_threshold == 10
        assert settings.allow_nsfw is True
        assert "media" in str(settings.media_dir)

    def test_settings_media_dir_defaults_to_project_media_folder(self):
        """MEDIA_DIR defaults to ./media when not specified."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
        }
        clean_env = {
            k: v for k, v in os.environ.items() if k != "MEDIA_DIR"
        }
        clean_env.update(env)

        with patch.dict(os.environ, clean_env, clear=True):
            from app.config import Settings

            settings = Settings()

        assert str(settings.media_dir).endswith("media")

    def test_settings_allow_nsfw_defaults_true(self):
        """ALLOW_NSFW defaults to True (user confirmed this default)."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
        }
        clean_env = {
            k: v for k, v in os.environ.items() if k != "ALLOW_NSFW"
        }
        clean_env.update(env)

        with patch.dict(os.environ, clean_env, clear=True):
            from app.config import Settings

            settings = Settings()

        assert settings.allow_nsfw is True


class TestSettingsValidation:
    """Settings rejects invalid or missing configuration."""

    def test_settings_missing_required_raises_validation_error(self):
        """Missing REDDIT_CLIENT_ID raises ValidationError."""
        env = {
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
        }
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k != "REDDIT_CLIENT_ID"
        }
        clean_env.update(env)

        with patch.dict(os.environ, clean_env, clear=True):
            from app.config import Settings

            with pytest.raises(ValidationError) as exc_info:
                Settings()

        assert "reddit_client_id" in str(exc_info.value).lower()

    def test_settings_invalid_interval_rejects_non_positive(self):
        """CHECK_INTERVAL_MINUTES=0 or negative is rejected."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
            "CHECK_INTERVAL_MINUTES": "0",
        }
        with patch.dict(os.environ, env, clear=True):
            from app.config import Settings

            with pytest.raises(ValidationError):
                Settings()

    def test_settings_negative_interval_rejected(self):
        """CHECK_INTERVAL_MINUTES=-5 is rejected."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
            "CHECK_INTERVAL_MINUTES": "-5",
        }
        with patch.dict(os.environ, env, clear=True):
            from app.config import Settings

            with pytest.raises(ValidationError):
                Settings()

    def test_settings_phash_threshold_clamped_to_valid_range(self):
        """Threshold outside [0, 64] is rejected (phash is 64-bit)."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
            "PHASH_THRESHOLD": "65",
        }
        with patch.dict(os.environ, env, clear=True):
            from app.config import Settings

            with pytest.raises(ValidationError):
                Settings()

    def test_settings_negative_phash_threshold_rejected(self):
        """Negative threshold is rejected."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
            "PHASH_THRESHOLD": "-1",
        }
        with patch.dict(os.environ, env, clear=True):
            from app.config import Settings

            with pytest.raises(ValidationError):
                Settings()

    def test_settings_zero_fetch_limit_rejected(self):
        """FETCH_LIMIT=0 is rejected (would trigger unbounded PRAW fetch)."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
            "FETCH_LIMIT": "0",
        }
        with patch.dict(os.environ, env, clear=True):
            from app.config import Settings

            with pytest.raises(ValidationError):
                Settings()

    def test_settings_negative_fetch_limit_rejected(self):
        """FETCH_LIMIT=-1 is rejected."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
            "FETCH_LIMIT": "-1",
        }
        with patch.dict(os.environ, env, clear=True):
            from app.config import Settings

            with pytest.raises(ValidationError):
                Settings()


class TestSettingsSubreddits:
    """Subreddit list parsing from comma-separated string."""

    def test_settings_subreddits_parsed_from_comma_separated_string(self):
        """SUBREDDITS='memes,dankmemes,me_irl' parsed to list."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
            "SUBREDDITS": "memes,dankmemes,me_irl",
        }
        with patch.dict(os.environ, env, clear=True):
            from app.config import Settings

            settings = Settings()

        assert settings.subreddits == ["memes", "dankmemes", "me_irl"]

    def test_settings_subreddits_default_list(self):
        """Default subreddits include standard meme subreddits."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
        }
        clean_env = {
            k: v for k, v in os.environ.items() if k != "SUBREDDITS"
        }
        clean_env.update(env)

        with patch.dict(os.environ, clean_env, clear=True):
            from app.config import Settings

            settings = Settings()

        assert "memes" in settings.subreddits
        assert "dankmemes" in settings.subreddits
        assert len(settings.subreddits) >= 3

    def test_settings_subreddits_strips_whitespace(self):
        """Whitespace around subreddit names is stripped."""
        env = {
            "REDDIT_CLIENT_ID": "id",
            "REDDIT_CLIENT_SECRET": "secret",
            "REDDIT_USER_AGENT": "agent",
            "REDDIT_USERNAME": "user",
            "REDDIT_PASSWORD": "pass",
            "SUBREDDITS": " memes , dankmemes , me_irl ",
        }
        with patch.dict(os.environ, env, clear=True):
            from app.config import Settings

            settings = Settings()

        assert settings.subreddits == ["memes", "dankmemes", "me_irl"]
