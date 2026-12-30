(function () {
  const dataEl = document.getElementById("dashboard-3d-data");
  let chartData = {};

  try {
    chartData = dataEl && dataEl.textContent ? JSON.parse(dataEl.textContent) : {};
  } catch (err) {
    console.error("Failed to parse 3D chart JSON:", err);
    return;
  }

  if (typeof Plotly === "undefined") {
    console.error("Plotly.js failed to load. Check script load order.");
    return;
  }

  const toNumArray = (arr) =>
    Array.isArray(arr) ? arr.map((v) => Number(v)).filter((n) => Number.isFinite(n)) : [];

  const regionLabels = Array.isArray(chartData.regionLabels) ? chartData.regionLabels.map(String) : [];
  const regionValues = toNumArray(chartData.regionValues);
  const trendLabels = Array.isArray(chartData.trendLabels || chartData.labels)
    ? (chartData.trendLabels || chartData.labels).map(String)
    : [];
  const rainfallData = toNumArray(chartData.rainfallData);
  const moistureData = toNumArray(chartData.moistureData);
  const observedYield = toNumArray(chartData.observedYield);
  const predictedYield = toNumArray(chartData.predictedYield);

  const palette = ["#1b4332", "#d97706", "#1565c0", "#6a1b9a", "#00838f", "#2d6a4f"];
  const plotlyConfig = { responsive: true, displaylogo: false };

  // --- 3D BAR GRAPH (MESH3D COLUMNS) ---
  function make3DBarBox(xCenter, yCenter, height, halfW, halfD, color, name, hoverText) {
    const x0 = xCenter - halfW;
    const x1 = xCenter + halfW;
    const y0 = yCenter - halfD;
    const y1 = yCenter + halfD;
    const z0 = 0;
    const z1 = Math.max(0, height);

    return {
      type: "mesh3d",
      name: name,
      showlegend: false,
      x: [x0, x1, x1, x0, x0, x1, x1, x0],
      y: [y0, y0, y1, y1, y0, y0, y1, y1],
      z: [z0, z0, z0, z0, z1, z1, z1, z1],
      i: [7, 0, 0, 0, 4, 4, 6, 6, 4, 0, 3, 2],
      j: [3, 4, 1, 2, 5, 6, 5, 2, 0, 1, 6, 3],
      k: [0, 7, 2, 3, 6, 7, 1, 1, 5, 5, 7, 6],
      color: color,
      opacity: 0.92,
      text: hoverText,
      hovertemplate: "%{text}<extra></extra>"
    };
  }

  const bar3DEl = document.getElementById("yield3DBarChart");
  if (bar3DEl && regionLabels.length && regionValues.length) {
    const count = Math.min(regionLabels.length, regionValues.length);
    const barTraces = [];

    for (let idx = 0; idx < count; idx++) {
      const reg = regionLabels[idx];
      const val = regionValues[idx];
      const color = palette[idx % palette.length];
      const hover = `Region: ${reg}<br>Total Yield: ${val} tons`;
      barTraces.push(make3DBarBox(idx, 0, val, 0.25, 0.25, color, reg, hover));
    }

    Plotly.newPlot(
      bar3DEl,
      barTraces,
      {
        margin: { l: 0, r: 0, b: 0, t: 16 },
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        scene: {
          xaxis: {
            title: "Region",
            tickmode: "array",
            tickvals: regionLabels.map((_, i) => i),
            ticktext: regionLabels
          },
          yaxis: {
            title: "",
            showticklabels: false,
            range: [-0.8, 0.8]
          },
          zaxis: {
            title: "Yield (tons)",
            rangemode: "tozero"
          },
          camera: { eye: { x: 1.5, y: 1.5, z: 1.15 } }
        }
      },
      plotlyConfig
    );
  }

  // --- TRUE 3D PIE GRAPH (MESH3D CYLINDER SECTORS) ---
  function make3DPieSector(startAngle, endAngle, radius, height, color, label, value, pct, pullDist = 0.08) {
    const midAngle = (startAngle + endAngle) / 2;
    const cx = pullDist * Math.cos(midAngle);
    const cy = pullDist * Math.sin(midAngle);

    const steps = 24;
    const xs = [];
    const ys = [];
    const zs = [];

    // Base point (bottom center)
    xs.push(cx); ys.push(cy); zs.push(0); // idx 0
    // Top point (top center)
    xs.push(cx); ys.push(cy); zs.push(height); // idx 1

    for (let s = 0; s <= steps; s++) {
      const angle = startAngle + (s / steps) * (endAngle - startAngle);
      const x = cx + radius * Math.cos(angle);
      const y = cy + radius * Math.sin(angle);
      xs.push(x); ys.push(y); zs.push(0);       // idx: 2 + 2*s (bottom outer)
      xs.push(x); ys.push(y); zs.push(height);  // idx: 2 + 2*s + 1 (top outer)
    }

    const i = [];
    const j = [];
    const k = [];

    // Bottom face (fan from idx 0)
    for (let s = 0; s < steps; s++) {
      i.push(0);
      j.push(2 + 2 * (s + 1));
      k.push(2 + 2 * s);
    }
    // Top face (fan from idx 1)
    for (let s = 0; s < steps; s++) {
      i.push(1);
      j.push(2 + 2 * s + 1);
      k.push(2 + 2 * (s + 1) + 1);
    }
    // Curved outer wall
    for (let s = 0; s < steps; s++) {
      const b0 = 2 + 2 * s;
      const t0 = b0 + 1;
      const b1 = 2 + 2 * (s + 1);
      const t1 = b1 + 1;

      i.push(b0); j.push(t0); k.push(b1);
      i.push(t0); j.push(t1); k.push(b1);
    }
    // Flat side 1 (start angle)
    i.push(0); j.push(2); k.push(3);
    i.push(0); j.push(3); k.push(1);
    // Flat side 2 (end angle)
    const lastB = 2 + 2 * steps;
    const lastT = lastB + 1;
    i.push(0); j.push(1); k.push(lastT);
    i.push(0); j.push(lastT); k.push(lastB);

    return {
      type: "mesh3d",
      name: `${label} (${pct}%)`,
      x: xs,
      y: ys,
      z: zs,
      i: i,
      j: j,
      k: k,
      color: color,
      opacity: 0.94,
      text: `<b>${label}</b><br>Yield: ${value} tons (${pct}%)`,
      hovertemplate: "%{text}<extra></extra>"
    };
  }

  const pie3DEl = document.getElementById("yield3DPieChart");
  if (pie3DEl && regionLabels.length && regionValues.length) {
    const total = regionValues.reduce((sum, val) => sum + val, 0) || 1;
    let currentAngle = 0;
    const pieTraces = [];

    for (let idx = 0; idx < regionLabels.length; idx++) {
      const reg = regionLabels[idx];
      const val = regionValues[idx];
      const pct = ((val / total) * 100).toFixed(1);
      const sweep = (val / total) * 2 * Math.PI;
      const color = palette[idx % palette.length];

      pieTraces.push(
        make3DPieSector(currentAngle, currentAngle + sweep, 1.0, 0.35, color, reg, val, pct, 0.08)
      );
      currentAngle += sweep;
    }

    Plotly.newPlot(
      pie3DEl,
      pieTraces,
      {
        margin: { l: 0, r: 0, b: 0, t: 16 },
        paper_bgcolor: "rgba(0,0,0,0)",
        showlegend: true,
        legend: { orientation: "h", y: -0.1 },
        scene: {
          xaxis: { showgrid: false, zeroline: false, showticklabels: false, title: "" },
          yaxis: { showgrid: false, zeroline: false, showticklabels: false, title: "" },
          zaxis: { showgrid: false, zeroline: false, showticklabels: false, title: "", range: [0, 0.8] },
          aspectmode: "manual",
          aspectratio: { x: 1, y: 1, z: 0.4 },
          camera: { eye: { x: 1.1, y: 1.1, z: 1.25 } }
        }
      },
      plotlyConfig
    );
  }

  // --- LINE GRAPH (RAIN_MOISTURE_YIELD) ---
  const lineEl =
    document.getElementById("yield3DLineChart") || document.getElementById("yield3DScatterChart");
  if (lineEl) {
    const len = Math.max(
      trendLabels.length,
      rainfallData.length,
      moistureData.length,
      observedYield.length,
      predictedYield.length
    );
    const xAxisLabels =
      trendLabels.length === len
        ? trendLabels
        : Array.from({ length: len }, (_, i) => trendLabels[i] || `Record ${i + 1}`);

    const lineTraces = [];

    if (rainfallData.length) {
      lineTraces.push({
        type: "scatter",
        mode: "lines+markers",
        name: "Rainfall (mm)",
        x: xAxisLabels.slice(0, rainfallData.length),
        y: rainfallData,
        line: { width: 3, color: "#1565c0" },
        marker: { size: 7, color: "#1565c0" }
      });
    }

    if (moistureData.length) {
      lineTraces.push({
        type: "scatter",
        mode: "lines+markers",
        name: "Soil Moisture (%)",
        x: xAxisLabels.slice(0, moistureData.length),
        y: moistureData,
        line: { width: 3, color: "#2d6a4f" },
        marker: { size: 7, symbol: "square", color: "#2d6a4f" }
      });
    }

    if (observedYield.length) {
      lineTraces.push({
        type: "scatter",
        mode: "lines+markers",
        name: "Observed Yield (tons)",
        x: xAxisLabels.slice(0, observedYield.length),
        y: observedYield,
        yaxis: "y2",
        line: { width: 3, dash: "solid", color: "#d97706" },
        marker: { size: 7, symbol: "diamond", color: "#d97706" }
      });
    }

    if (predictedYield.length) {
      lineTraces.push({
        type: "scatter",
        mode: "lines+markers",
        name: "Predicted Yield (tons)",
        x: xAxisLabels.slice(0, predictedYield.length),
        y: predictedYield,
        yaxis: "y2",
        line: { width: 2.5, dash: "dot", color: "#6a1b9a" },
        marker: { size: 6, symbol: "triangle-up", color: "#6a1b9a" }
      });
    }

    if (lineTraces.length) {
      Plotly.newPlot(
        lineEl,
        lineTraces,
        {
          margin: { l: 55, r: 55, b: 60, t: 24 },
          paper_bgcolor: "rgba(0,0,0,0)",
          plot_bgcolor: "rgba(0,0,0,0)",
          xaxis: { title: "Observation", tickangle: -20 },
          yaxis: { title: "Rainfall (mm) / Moisture (%)", rangemode: "tozero" },
          yaxis2: {
            title: "Yield (tons)",
            overlaying: "y",
            side: "right",
            rangemode: "tozero",
            showgrid: false
          },
          legend: { orientation: "h", y: 1.14 }
        },
        plotlyConfig
      );
    }
  }
})();