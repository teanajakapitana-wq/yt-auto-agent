# Security Policy

## Reporting a vulnerability

Please do not report security issues in public GitHub issues.

Contact the repository maintainer privately through the contact method listed on the maintainer's GitHub profile. Include the affected file or feature, impact, and steps to reproduce where safe.

## Credential handling

- Never commit `.env`, Google OAuth client secrets, OAuth token files, or API keys.
- Revoke and rotate any credential that may have been exposed.
- Remove personal data and private video URLs from logs before sharing them.
- Use a dedicated Google Cloud project and grant only the permissions required by this application.

This project is provided as-is. Review the code and configuration before using it with a production YouTube channel.
