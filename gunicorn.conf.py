import os

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
workers = 2
threads = 4
timeout = 65
graceful_timeout = 65
control_socket_disable = True
# Never put request bodies, device identifiers or upstream responses in access logs.
accesslog = None
errorlog = "-"
