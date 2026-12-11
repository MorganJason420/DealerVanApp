import reflex as rx

config = rx.Config(
    app_name="DealerVanApp_Shared",
    frontend_port=3000,
    backend_port=3000,
    # Hide the sticky "Built with Reflex" badge in production builds.
    show_built_with_reflex=False,
    plugins=[
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
        rx.plugins.RadixThemesPlugin(
            theme=rx.theme(appearance="light", accent_color="blue", gray_color="slate"),
        ),
    ],
)