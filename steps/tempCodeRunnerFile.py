def ask_llm(prompt, timeout=180):
    env = dict(l.strip().split("=", 1) for l in read(".env").splitlines() if "=" in l)
    body = {"model": env["OMNIROUTE_MODEL"], "stream": False,
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(env["OMNIROUTE_URL"] + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + env["OMNIROUTE_KEY"]})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["choices"][0]["message"]["content"]