"""JSON de ejemplo con la misma forma que los que manda Meta al webhook."""


def payload_texto(texto="hola", numero="5491112345678", nombre="Ana", mensaje_id="wamid.TEST1"):
    """Un mensaje de texto común."""
    return {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "WABA_ID",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "metadata": {"display_phone_number": "15550000000", "phone_number_id": "123"},
                    "contacts": [{"wa_id": numero, "profile": {"name": nombre}}],
                    "messages": [{
                        "id": mensaje_id,
                        "from": numero,
                        "timestamp": "1731950000",
                        "type": "text",
                        "text": {"body": texto},
                    }],
                },
            }],
        }],
    }


def payload_estado():
    """Aviso de estado: Meta informa que un mensaje NUESTRO fue entregado."""
    return {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "WABA_ID",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "metadata": {"display_phone_number": "15550000000", "phone_number_id": "123"},
                    "statuses": [{
                        "id": "wamid.ENVIADO",
                        "status": "delivered",
                        "timestamp": "1731950001",
                        "recipient_id": "541112345678",
                    }],
                },
            }],
        }],
    }


def payload_imagen():
    """Un mensaje con una imagen (foto de WhatsApp)."""
    payload = payload_texto(mensaje_id="wamid.IMG")
    mensaje = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    mensaje["type"] = "image"
    del mensaje["text"]
    mensaje["image"] = {"id": "MEDIA_ID", "mime_type": "image/jpeg"}
    return payload


def payload_video():
    """Un mensaje de un tipo que el bot no maneja (video)."""
    payload = payload_texto(mensaje_id="wamid.VIDEO")
    mensaje = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    mensaje["type"] = "video"
    del mensaje["text"]
    mensaje["video"] = {"id": "MEDIA_ID", "mime_type": "video/mp4"}
    return payload
