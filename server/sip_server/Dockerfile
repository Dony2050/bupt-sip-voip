FROM python:3.11-slim

WORKDIR /app
COPY bupt_sip_server.py /app/bupt_sip_server.py
COPY accounts.example.json /app/accounts.json

EXPOSE 5060/udp 5060/tcp

ENTRYPOINT ["python3", "/app/bupt_sip_server.py"]
CMD ["--host", "127.0.0.1", "--port", "5060", "--accounts-file", "/app/accounts.json"]
