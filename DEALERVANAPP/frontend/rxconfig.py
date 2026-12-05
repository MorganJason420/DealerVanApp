
import reflex as rx

config = rx.Config(
    app_name="DealerVanApp_Shared",
    frontend_port=3000,
    backend_port=8100,
    api_url="http://localhost:8100",
    plugins=[
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
        rx.plugins.RadixThemesPlugin(),
    ],
)
