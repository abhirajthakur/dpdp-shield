"""FastAPI application factory."""

from fastapi import FastAPI

from dpdp_shield.api.routes.health import router as health_router


def create_app() -> FastAPI:
    app = FastAPI(title="dpdp-shield")
    app.include_router(health_router)
    return app


app = create_app()


def main():
    import uvicorn

    uvicorn.run("dpdp_shield.api.app:app", reload=True)


if __name__ == "__main__":
    main()
