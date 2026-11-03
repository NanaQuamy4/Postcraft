# Security

Postcraft stores people's API keys and their Facebook and Instagram access, so security reports matter a lot.

## Reporting a problem

Please **don't open a public issue** for security problems. Report them privately through GitHub instead: on the repository, go to **Security → Report a vulnerability**.

Include what you found, how to reproduce it, and what someone could do with it. You'll get a reply as soon as possible, and credit in the fix if you'd like.

## How Postcraft protects users

- Keys and tokens are encrypted on the user's computer (`data/secret.key`) and are only ever shown masked in the interface.
- The web interface only accepts connections from the same computer (127.0.0.1). It rejects requests from other websites and other host names.
- Uploads are checked by their contents, not their names, and stored under the app's own data folder.
- Nothing is posted without the user's approval.

If you find a way around any of these, that's exactly what we want to hear about.
