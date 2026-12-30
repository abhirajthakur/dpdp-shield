"""FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from dpdp_shield.api.routes.api_keys import router as api_keys_router
from dpdp_shield.api.routes.audit import router as audit_router
from dpdp_shield.api.routes.chat import router as chat_router
from dpdp_shield.api.routes.chat_completions import router as chat_completions_router
from dpdp_shield.api.routes.health import router as health_router
from dpdp_shield.api.routes.users import router as users_router


def create_app() -> FastAPI:
    app = FastAPI(title="dpdp-shield")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(chat_completions_router)
    app.include_router(chat_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(users_router, prefix="/api")
    app.include_router(api_keys_router, prefix="/api")

    return app


app = create_app()


def main():
    import uvicorn

    uvicorn.run("dpdp_shield.api.app:app", reload=True)


if __name__ == "__main__":
    main()
