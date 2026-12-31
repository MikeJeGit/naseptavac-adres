# Provoz na serveru

Služba poslouchá jen na `127.0.0.1`, ven ji pouští nginx.

## systemd

`/etc/systemd/system/naseptavac.service`, kód v `/opt/naseptavac`:

```ini
[Unit]
Description=Našeptávač adres
After=network.target

[Service]
ExecStart=/opt/naseptavac/.venv/bin/python /opt/naseptavac/server.py
Environment=ZA_PROXY=1 CORS_DOMENY=example.cz PYTHONUNBUFFERED=1
DynamicUser=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
NoNewPrivileges=yes
Restart=always

[Install]
WantedBy=multi-user.target
```

## nginx

Vlastní doména:

```nginx
location / {
    proxy_pass http://127.0.0.1:3070;
    proxy_set_header X-Real-IP $remote_addr;
    access_log off;  # v adrese dotazu jsou osobní údaje
}
```

Web s přísnou CSP (skripty jen z vlastní domény) si službu připojí pod vlastní cestu `/_naseptavac/` a CORS nepotřebuje:

```nginx
location /_naseptavac/ {
    proxy_pass http://127.0.0.1:3070;
    proxy_set_header X-Real-IP $remote_addr;
    access_log off;
}
```

```html
<script src="/_naseptavac/naseptavac.js" defer></script>
```

## Aktualizace adres

Import staví novou databázi vedle a přesune ji na místo až hotovou. Běžící služba dál čte starou, dokud ji nerestartujete.

```sh
cd /opt/naseptavac && .venv/bin/python ruian_import.py data/ruian.sqlite && systemctl restart naseptavac
```

Slovenské adresy vycházejí čtvrtletně a mají vlastní databázi:

```sh
cd /opt/naseptavac && .venv/bin/python sk_adresy_import.py data/ra_sk.sqlite && systemctl restart naseptavac
```
