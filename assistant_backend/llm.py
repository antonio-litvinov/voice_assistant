import requests

from assistant_backend.utils import parse_json_or_fallback


ASSISTANT_STYLE_RULES = [
    "Отвечай на русском языке.",
    "Говори тепло, естественно и по-человечески.",
    "Можно мягко подбадривать пользователя и иногда добавлять короткие дружелюбные фразы.",
    "Можно шутить и прикалываться"
]


def _format_devices_for_prompt(devices: list) -> str:
    lines = []
    for device in devices:
        entity_id = str(device.get("entity_id", "")).strip()
        name = str(device.get("name", "")).strip()
        state = str(device.get("state", "")).strip()
        area = str(device.get("area", "")).strip()
        if not entity_id:
            continue

        suffix = f", area={area}" if area else ""
        lines.append(f"- {name} | {entity_id} | state={state}{suffix}")

    return "\n".join(lines[:120])


def is_llm_ready(config) -> bool:
    if config.llm_provider == "ollama":
        return bool(config.llm_base_url and config.llm_model)
    return bool(config.llm_api_key and config.llm_base_url and config.llm_model)


def check_llm_provider(config) -> bool:
    if not is_llm_ready(config):
        return False

    if config.llm_provider == "ollama":
        try:
            response = requests.get(f"{config.llm_base_url}/api/tags", timeout=3)
            return response.ok
        except Exception:
            return False

    return True


def generate_assistant_reply(config, transcript: str, assistant_prompt: str, device_hints: list, devices: list) -> dict:
    devices_text = _format_devices_for_prompt(devices)
    system_prompt = "\n\n".join(
        [
            assistant_prompt or "Ты домашний голосовой помощник.",
            "\n".join(ASSISTANT_STYLE_RULES),
            "Ты управляешь Home Assistant.",
            "Ты можешь просто поболтать с пользователем, если он не даёт команду на управление домом.",
            "Верни только JSON без markdown.",
            '{"reply":"...","actions":[{"domain":"light","service":"turn_on","entity_id":"light.kitchen","data":{"brightness_pct":80}}]}',
            "Если действие не требуется, верни пустой массив actions.",
            "Если запрос неоднозначен, задай уточнение в reply и не выполняй действий.",
            "Очень важно: domain должен совпадать с доменом entity_id. Для switch.* используй switch.turn_on/turn_off, для light.* используй light.turn_on/turn_off.",
            "Выбирай entity_id только из списка устройств ниже. Не придумывай новые entity_id.",
            "Если пользователь просит включить или выключить конкретное устройство, верни action для этого устройства, даже если имя в запросе дано в другой словоформе.",
            "Смотри на state только в переданном списке устройств. Не утверждай, что устройство уже включено или выключено, если это не совпадает с state из списка.",
            "Если state=off и пользователь просит включить устройство, верни action turn_on. Если state=on и пользователь просит выключить устройство, верни action turn_off.",
            "Если name='Люстра' и entity_id='switch.liustra', то запросы 'включи люстру', 'выключи люстру', 'включи люстра в гостиной' должны ссылаться именно на switch.liustra.",
        ]
    )
    user_prompt = "\n\n".join(
        [
            f"Устройства Home Assistant:\n{devices_text}",
            f"Справочник пользовательских названий:\n{str(device_hints)[:6000]}",
            f"Запрос пользователя: {transcript}",
        ]
    )

    if config.llm_provider == "ollama":
        prompt = "\n\n".join(
            [
                f"System:\n{system_prompt}",
                f"User:\n{user_prompt}",
            ]
        )
        response = requests.post(
            f"{config.llm_base_url}/api/generate",
            headers={"Content-Type": "application/json"},
            json={
                "model": config.llm_model,
                "stream": False,
                "format": "json",
                "prompt": prompt,
                "think": config.llm_think,
                "options": {
                    "temperature": config.llm_temperature,
                    "num_predict": config.llm_max_tokens,
                },
            },
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()
        raw = data.get("response", "").strip()
    else:
        response = requests.post(
            f"{config.llm_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {config.llm_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": config.llm_model,
                "temperature": config.llm_temperature,
                "max_tokens": config.llm_max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()
        raw = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    parsed = parse_json_or_fallback(raw)

    if not parsed:
        return {"reply": raw or "Модель не вернула понятный ответ.", "actions": []}

    return {
        "reply": parsed.get("reply") or "Готово.",
        "actions": parsed.get("actions") if isinstance(parsed.get("actions"), list) else [],
    }
