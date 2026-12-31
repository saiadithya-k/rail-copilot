# The control room with the invented sample railway, so the image carries no timetable of unclear licence.
#   docker build -t rail-copilot . && docker run -p 8000:8000 rail-copilot
# For the real timetable, run scripts/setup_data.py first and add:  -v ./data:/app/data -e RAIL_REGION=south
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY models ./models
COPY results ./results
COPY data/rules.json ./data/rules.json
COPY data/sample ./data/sample
RUN pip install --no-cache-dir -e . && useradd app && chown -R app /app
USER app
ENV RAIL_REGION=sample
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["python", "-m", "railcopilot.web", "--host", "0.0.0.0", "--no-browser"]
