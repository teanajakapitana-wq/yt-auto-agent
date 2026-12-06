# Contributing

Thanks for helping improve YT Auto Agent.

## Before opening a pull request

1. Keep changes focused and explain the reason for the change.
2. Add or update unit tests for changed behavior.
3. Run the test suite locally:

   ```powershell
   python -m unittest discover -s tests -v
   ```

4. Never include `.env`, OAuth credentials, access tokens, video files, or personal data.
5. Update the README when commands, configuration, or user-facing behavior changes.

## Pull requests

Include a short summary, testing notes, and any relevant screenshots or logs with secrets removed. Do not submit changes that bypass YouTube authorization or platform safeguards.
