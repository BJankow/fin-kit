# Caddy

Back to [README](../../../README.md).

Gives the apps names instead of ports. [Caddy](https://caddyserver.com) listens on port 80 of
this machine, reads the name in each request and passes it to the right container. Start it as
in [Docker Compose](../README.md).

| Address | App |
|---|---|
| <http://fin-kit.localhost> | [Glance](../glance/README.md) |
| <http://windmill.fin-kit.localhost> | [Windmill](../windmill/README.md); `fin-kit.localhost/windmill` leads here too |
| <http://tube.fin-kit.localhost> | [Tube](../tube/README.md) |

## Add an app

Add three lines like the others to [Caddyfile](config/Caddyfile), with the name of the app's
service and its port inside the container, then:

```bash
docker compose -f deploy/compose/compose.yml restart caddy
```

## Good to know

- The names need no DNS: everything ending in `.localhost` means this machine. So they work
  only here, not on a phone or another computer.
- An empty page means the app behind the name is not running.
- It needs port 80 free. `ss -ltn` shows what is in use.
- Without Caddy the apps still work on their own ports, set in each module's `.env.example`.
