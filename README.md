# pxtract

Extract emails from every commit `.patch` across all branches of all public repos of a GitHub user.

Walks the GitHub API to collect every commit, fetches each commit's `.patch`, and pulls the email from the `From:` header:

```
From: Jane Doe <jane@example.com>
```

## Install

```bash
python -m venv .venv
.venv\Scripts\activate          # windows
# source .venv/bin/activate     # linux/mac
pip install -r requirements.txt
```

## GitHub token (recommended)

Without a token GitHub allows only **60 requests/hour** — fine for tiny profiles, fails fast on big ones. A token raises it to **5000/hour**.

1. Go to https://github.com/settings/tokens
2. **Generate new token (classic)** → no scopes needed for public repos
3. Copy it, then create a `.env` file in this folder:

```
GITHUB_TOKEN=your_token_here
```

(see `.env.example`)

## Usage

```bash
python pxtract.py -u <username> [-o out.txt] [-t 10]
```

| flag | description |
|------|-------------|
| `-u`, `--username` | github username (required) |
| `-o`, `--output` | save results to a txt file |
| `-t`, `--threads` | thread count for patch fetching (default 10) |
| `--include-noreply` | keep github `noreply` addresses (dropped by default) |

## Examples

```bash
# print to screen
python pxtract.py -u octocat

# save to file, 20 threads
python pxtract.py -u octocat -o emails.txt -t 20

# include noreply addresses
python pxtract.py -u octocat --include-noreply -o emails.txt
```

Output is `email <tab> name <tab> source_url`, with realtime findings shown as they are discovered.

## Disclaimer

For authorized OSINT, security research, and educational use only. All data comes from public GitHub commit metadata. Respect GitHub's terms of service and applicable privacy laws.
