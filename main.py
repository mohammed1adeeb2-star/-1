import os

import certifi

# شهادات الاتصال الآمن داخل أندرويد
os.environ["SSL_CERT_FILE"] = certifi.where()

import server

server.app.run(host="127.0.0.1", port=10000, debug=False, use_reloader=False, threaded=True)
