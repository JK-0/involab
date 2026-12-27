# Security Policy

## Reporting a vulnerability

**Please don't open a public issue for security problems.**

Report them privately through GitHub: go to the repository's **Security** tab → **Report a vulnerability**. Include:

- what the problem is and where (file, URL or feature);
- steps to reproduce, or a proof of concept;
- the impact as you understand it.

You'll get an acknowledgement as soon as possible. Once a fix is ready, we'll agree on disclosure timing with you, and credit you if you'd like.

## Scope

Reports are welcome for this code and for the hosted service at https://involab.io, for example:

- getting at another user's data (invoices, clients, API keys, payments);
- bypassing sign-in, credits or rate limits;
- forging payment or webhook events;
- leaking secrets or stored gateway credentials.

Please don't run automated scans that put heavy load on involab.io, access data that isn't yours, or use social engineering.

## Supported versions

Only the latest code on `main` gets security fixes.
