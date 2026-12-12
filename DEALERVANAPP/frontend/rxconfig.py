
import os
import reflex as rx

render_port = int(os.environ.get("PORT", "3000"))

config = rx.Config(
    app_name="DealerVanApp_Shared",
    frontend_port=render_port,
    backend_port=render_port,
    backend_host="0.0.0.0",
    show_built_with_reflex=False,
    plugins=[
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
        rx.plugins.RadixThemesPlugin(
            theme=rx.theme(
                appearance="light",
                accent_color="blue",
                gray_color="slate",
            ),
        ),
    ],
)
