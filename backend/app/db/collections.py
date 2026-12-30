"""MongoDB collection names, defined once.

Collections planned for later phases (profiles, resumes, jobs, applications...)
are described in docs/DATABASE_DESIGN.md and are added here as they are built.
"""

from typing import Final

USERS: Final = "users"
REFRESH_SESSIONS: Final = "refresh_sessions"
PASSWORD_RESET_TOKENS: Final = "password_reset_tokens"  # noqa: S105 - a collection name.
AUDIT_LOGS: Final = "audit_logs"
INVITATIONS: Final = "invitations"
PROFILES: Final = "profiles"
EXPERIENCES: Final = "experiences"
RESUMES: Final = "resumes"
APPLICATION_PREFERENCES: Final = "application_preferences"
JOB_SOURCES: Final = "job_sources"
JOBS: Final = "jobs"
JOB_MATCHES: Final = "job_matches"
MATCH_RUNS: Final = "match_runs"
APPLICATIONS: Final = "applications"
APPLICATION_EVENTS: Final = "application_events"
NOTIFICATIONS: Final = "notifications"
AUTOMATION_SETTINGS: Final = "automation_settings"
AUTOMATION_RUNS: Final = "automation_runs"
# GridFS bucket for resume files: creates `resume_files.files` and `resume_files.chunks`.
RESUME_FILES_BUCKET: Final = "resume_files"
