Pick by `free -h` (T0.1): >= 28 GB total RAM -> `8gb-32gb-ram`, about 16 GB -> `8gb-16gb-ram`.
Select it per machine with `TWENTYONE_PROFILE=<name>` in `.env` (not committed), so a friend's machine
can use a different profile without editing shared files.
Add a profile: copy a file and change only what differs. Roles that share a model should share `num_ctx`,
otherwise Ollama reloads the model every time you switch between them (settings.py warns about this).
