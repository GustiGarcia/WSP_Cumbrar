"""
Capa de inteligencia artificial.

    base.py     qué tiene que saber hacer CUALQUIER proveedor (la "interfaz")
    gemini.py   implementación con Gemini (Google AI Studio)
    fabrica.py  elige el proveedor según el .env (PROVEEDOR_IA)

Para sumar otro proveedor (por ejemplo GPT Luna de OpenAI) se agrega un
archivo nuevo con una clase que tenga el método responder() y se registra
en fabrica.py. El resto del bot no cambia.
"""
