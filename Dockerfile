FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY fd_workspace_mcp ./fd_workspace_mcp
RUN pip install --no-cache-dir .

EXPOSE 15730
ENTRYPOINT ["fd-workspace-service"]
# The lease host is one directory per tenant. Override in the deployment.
CMD ["--listen", "0.0.0.0:15730", "--tenants", "/data/workspaces"]
