import sys
import os
from pathlib import Path
import polars as pl
import numpy as np
import matplotlib

# Add src folder to PYTHONPATH dynamically before local imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
# Use Agg backend to avoid GUI display server errors during automated runs
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def get_repo_root():
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "justfile").exists():
            return parent
    for parent in [current] + list(current.parents):
        if (parent / "pyproject.toml").exists():
            return parent
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def load_per_service_baseline_metrics(repo_root):
    """
    Loads baseline metrics broken down by service: ad, payment, recommendation.
    """
    import json
    from dockerfile_smells.scanners.normalizer import (
        deduplicate_unique_cves,
        parse_and_normalize_grype,
        parse_and_normalize_trivy,
    )
    
    use_rehearsal_aws = os.environ.get("USE_REHEARSAL_AWS", "").lower() in ("true", "1", "yes")
    if use_rehearsal_aws:
        raw_dir = repo_root / "experiment/results/raw/rehearsal-aws"
    else:
        raw_dir = repo_root / "experiment/results/raw"
        
    services = ["ad", "payment", "recommendation"]
    per_service_metrics = {}
    
    for s in services:
        metrics = {
            "success_rate": 0.0,
            "smell_prevalence": 0.0,
            "image_size_mb": 0.0,
            "hadolint_warnings": 0.0,
            "grype_vulns": 0.0,
            "trivy_vulns": 0.0
        }
        
        run_dir = raw_dir / f"baseline-{s}"
        if not run_dir.exists():
            per_service_metrics[s] = metrics
            continue
            
        # Parse outcome
        outcome_path = run_dir / "outcome.json"
        if outcome_path.exists():
            try:
                with open(outcome_path, "r") as f_in:
                    out_data = json.load(f_in)
                if out_data.get("functional_outcome") == "FUNCTIONAL_SUCCESS":
                    metrics["success_rate"] = 100.0
                size = out_data.get("image_size_bytes")
                if size is not None:
                    metrics["image_size_mb"] = size / (1024 * 1024)
            except Exception:
                pass
                
        # Parse smells
        smells_path = run_dir / "smells.json"
        if smells_path.exists():
            try:
                with open(smells_path, "r") as f_in:
                    smell_data = json.load(f_in)
                if isinstance(smell_data, dict) and isinstance(smell_data.get("smells"), dict):
                    prevalence = smell_data.get("metrics", {}).get("prevalence")
                    if prevalence is not None:
                        metrics["smell_prevalence"] = float(prevalence)
            except Exception:
                pass
                
        # Parse Hadolint
        hado_path = run_dir / "hadolint.json"
        if hado_path.exists():
            try:
                with open(hado_path, "r") as f_in:
                    hado_list = json.load(f_in)
                if isinstance(hado_list, list):
                    metrics["hadolint_warnings"] = float(len(hado_list))
            except Exception:
                pass
                
        # Parse Grype
        grype_path = run_dir / "grype.json"
        if grype_path.exists():
            try:
                with open(grype_path, "r") as f_in:
                    grype_data = json.load(f_in)
                if isinstance(grype_data, dict) and isinstance(grype_data.get("matches"), list):
                    unique_grype = deduplicate_unique_cves(parse_and_normalize_grype(grype_data))
                    metrics["grype_vulns"] = float(len(unique_grype))
            except Exception:
                pass
                
        # Parse Trivy
        trivy_path = run_dir / "trivy.json"
        if trivy_path.exists():
            try:
                with open(trivy_path, "r", encoding="utf-8") as f_in:
                    trivy_data = json.load(f_in)
                if isinstance(trivy_data, dict) and ("Results" in trivy_data or "SchemaVersion" in trivy_data):
                    unique_trivy = deduplicate_unique_cves(parse_and_normalize_trivy(trivy_data))
                    metrics["trivy_vulns"] = float(len(unique_trivy))
            except Exception:
                pass
                
        per_service_metrics[s] = metrics
        
    return per_service_metrics

def run_per_service_plotting():
    print("==================================================")
    print("  Dockerfile Study - Per-Service Plotting Phase   ")
    print("==================================================")
    
    root = get_repo_root()
    parquet_path = root / "experiment/results/derived/runs.parquet"
    figures_dir = root / "latex/generated/figures_per_service"
    
    figures_dir.mkdir(parents=True, exist_ok=True)
    
    # Load per-service human baseline metrics
    baseline_service_metrics = load_per_service_baseline_metrics(root)
    
    if not parquet_path.exists():
        print(f"[FAILURE] Parquet dataset missing at {parquet_path}. Run aggregate first!")
        sys.exit(1)
        
    df = pl.read_parquet(parquet_path)
    print(f"[PROGRESS] Loaded master dataset runs.parquet (rows: {df.height})", flush=True)
    
    models = ["m1", "m2", "m3", "m4"]
    model_names_map = {
        "m1": "GPT-5.5",
        "m2": "Claude Sonnet 5",
        "m3": "Gemini 3.6 Flash",
        "m4": "Kimi K3",
        "baseline": "Human Baseline"
    }
    conditions = ["metadata-only", "repository-aware"]
    services = ["ad", "payment", "recommendation"]
    service_names_map = {
        "ad": "AdService (Java)",
        "payment": "PaymentService (Node.js)",
        "recommendation": "RecommendationService (Python)"
    }
    
    width = 0.35
    color_meta = "#94a3b8"  # slate gray
    color_repo = "#1e40af"  # steel blue
    
    # Helpers for writing labels on top of bars
    def autolabel_pct(rects, ax):
        for rect in rects:
            height = rect.get_height()
            ax.annotate(f"{height:.0f}%",
                        xy=(rect.get_x() + rect.get_width() / 2, height),
                        xytext=(0, 3),
                        textcoords="offset points",
                        ha="center", va="bottom", fontsize=9)
            
    def autolabel_float(rects, ax, fmt="{:.2f}", zero_label=None):
        for rect in rects:
            height = rect.get_height()
            if zero_label is not None and abs(height) < 1e-5:
                label = zero_label
            else:
                label = fmt.format(height)
            ax.annotate(label,
                        xy=(rect.get_x() + rect.get_width() / 2, height),
                        xytext=(0, 3),
                        textcoords="offset points",
                        ha="center", va="bottom", fontsize=9)

    for service in services:
        service_title = service_names_map[service]
        s_df = df.filter(pl.col("service") == service)
        base_metrics = baseline_service_metrics.get(service, {})
        
        print(f"\n[PROGRESS] Generating figures for service: {service} ({service_title})...")
        
        # 1. Functional Success Rate
        success_rates = {cond: [] for cond in conditions}
        success_sems = {cond: [] for cond in conditions}
        for cond in conditions:
            for m in models:
                m_cond_df = s_df.filter((pl.col("model_code") == m) & (pl.col("condition") == cond))
                total = m_cond_df.height
                if total > 0:
                    successes = m_cond_df.filter(pl.col("functional_outcome") == "FUNCTIONAL_SUCCESS").height
                    p = successes / total
                    rate = p * 100
                    sem_p = np.sqrt(p * (1 - p) / total)
                    success_rates[cond].append(rate)
                    success_sems[cond].append(sem_p * 100)
                else:
                    success_rates[cond].append(0.0)
                    success_sems[cond].append(0.0)
                    
        fig, ax = plt.subplots(figsize=(8, 5))
        x = range(len(models))
        rects1 = ax.bar([i - width/2 for i in x], success_rates["metadata-only"], width, yerr=success_sems["metadata-only"], label="Metadata-Only", color=color_meta, error_kw=dict(capsize=4, ecolor="#475569", elinewidth=1.2))
        rects2 = ax.bar([i + width/2 for i in x], success_rates["repository-aware"], width, yerr=success_sems["repository-aware"], label="Repository-Aware", color=color_repo, error_kw=dict(capsize=4, ecolor="#1e3a8a", elinewidth=1.2))
        
        ax.set_ylabel("gRPC Functional Success Rate (%)", fontsize=11, fontweight="bold")
        ax.set_xlabel("Model Provider & Identifier", fontsize=11, fontweight="bold")
        ax.set_title(f"Functional Verification Success Rate - {service_title}", fontsize=12, fontweight="bold", pad=15)
        ax.set_xticks(x)
        ax.set_xticklabels([model_names_map[m] for m in models], fontsize=10, fontweight="bold")
        ax.set_ylim(0, 115)
        ax.axhline(y=base_metrics.get("success_rate", 100.0), color="#d97706", linestyle="--", linewidth=1.5, label="Human Baseline Control")
        ax.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0")
        ax.grid(axis="y", linestyle="--", alpha=0.5)
        autolabel_pct(rects1, ax)
        autolabel_pct(rects2, ax)
        
        fig.tight_layout()
        f1_path = figures_dir / f"functional_outcomes_{service}.png"
        plt.savefig(f1_path, dpi=300)
        plt.close()
        print(f" - [SUCCESS] Wrote Functional Success Rate plot to {f1_path}")

        # 2. Smell Prevalence
        prevalence_means = {cond: [] for cond in conditions}
        prevalence_sems = {cond: [] for cond in conditions}
        for cond in conditions:
            for m in models:
                m_cond_df = s_df.filter((pl.col("model_code") == m) & (pl.col("condition") == cond))
                vals = m_cond_df["smell_prevalence"].drop_nulls().to_numpy()
                mean_p = np.mean(vals) if len(vals) > 0 else 0.0
                sem_p = np.std(vals, ddof=1) / np.sqrt(len(vals)) if len(vals) > 1 else 0.0
                prevalence_means[cond].append(mean_p)
                prevalence_sems[cond].append(sem_p)
                
        fig, ax = plt.subplots(figsize=(8, 5))
        rects1 = ax.bar([i - width/2 for i in x], prevalence_means["metadata-only"], width, yerr=prevalence_sems["metadata-only"], label="Metadata-Only", color=color_meta, error_kw=dict(capsize=4, ecolor="#475569", elinewidth=1.2))
        rects2 = ax.bar([i + width/2 for i in x], prevalence_means["repository-aware"], width, yerr=prevalence_sems["repository-aware"], label="Repository-Aware", color=color_repo, error_kw=dict(capsize=4, ecolor="#1e3a8a", elinewidth=1.2))
        
        ax.set_ylabel("Mean Dockerfile Smell Prevalence", fontsize=11, fontweight="bold")
        ax.set_xlabel("Model Provider & Identifier", fontsize=11, fontweight="bold")
        ax.set_title(f"Dockerfile Smell Prevalence - {service_title}", fontsize=12, fontweight="bold", pad=15)
        ax.set_xticks(x)
        ax.set_xticklabels([model_names_map[m] for m in models], fontsize=10, fontweight="bold")
        max_prev_val = max(
            prevalence_means["metadata-only"] + prevalence_means["repository-aware"]
            + [base_metrics.get("smell_prevalence", 0.0), 0.375]
        )
        ax.set_ylim(0, max_prev_val * 1.2)
        ax.axhline(y=base_metrics.get("smell_prevalence", 0.0), color="#d97706", linestyle="--", linewidth=1.5, label="Human Baseline Control")
        ax.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0")
        ax.grid(axis="y", linestyle="--", alpha=0.5)
        autolabel_float(rects1, ax)
        autolabel_float(rects2, ax)
        
        fig.tight_layout()
        f2_path = figures_dir / f"smell_prevalence_{service}.png"
        plt.savefig(f2_path, dpi=300)
        plt.close()
        print(f" - [SUCCESS] Wrote Smell Prevalence plot to {f2_path}")

        # 3. Image Size Bloat
        image_sizes_mb = {cond: [] for cond in conditions}
        image_sizes_sems = {cond: [] for cond in conditions}
        for cond in conditions:
            for m in models:
                m_cond_df = s_df.filter((pl.col("model_code") == m) & (pl.col("condition") == cond))
                sizes = m_cond_df["image_size_bytes"].drop_nulls().to_numpy()
                if len(sizes) > 0:
                    sizes_mb = sizes / (1024 * 1024)
                    mean_size_mb = np.mean(sizes_mb)
                    sem_size_mb = np.std(sizes_mb, ddof=1) / np.sqrt(len(sizes_mb)) if len(sizes_mb) > 1 else 0.0
                    image_sizes_mb[cond].append(mean_size_mb)
                    image_sizes_sems[cond].append(sem_size_mb)
                else:
                    image_sizes_mb[cond].append(0.0)
                    image_sizes_sems[cond].append(0.0)
                    
        fig, ax = plt.subplots(figsize=(8, 5))
        rects1 = ax.bar([i - width/2 for i in x], image_sizes_mb["metadata-only"], width, yerr=image_sizes_sems["metadata-only"], label="Metadata-Only", color=color_meta, error_kw=dict(capsize=4, ecolor="#475569", elinewidth=1.2))
        rects2 = ax.bar([i + width/2 for i in x], image_sizes_mb["repository-aware"], width, yerr=image_sizes_sems["repository-aware"], label="Repository-Aware", color=color_repo, error_kw=dict(capsize=4, ecolor="#1e3a8a", elinewidth=1.2))
        
        ax.set_ylabel("Mean Compiled SUT Image Size (MB)", fontsize=11, fontweight="bold")
        ax.set_xlabel("Model Provider & Identifier", fontsize=11, fontweight="bold")
        ax.set_title(f"Compiled Docker SUT Image Size Bloat - {service_title}", fontsize=12, fontweight="bold", pad=15)
        ax.set_xticks(x)
        ax.set_xticklabels([model_names_map[m] for m in models], fontsize=10, fontweight="bold")
        max_val = max(max(image_sizes_mb["metadata-only"]), max(image_sizes_mb["repository-aware"]), base_metrics.get("image_size_mb", 50.0), 50)
        ax.set_ylim(0, max_val * 1.2)
        ax.axhline(y=base_metrics.get("image_size_mb", 0.0), color="#d97706", linestyle="--", linewidth=1.5, label="Human Baseline Control")
        ax.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0")
        ax.grid(axis="y", linestyle="--", alpha=0.5)
        autolabel_float(rects1, ax, "{:.1f} MB", zero_label="No Build")
        autolabel_float(rects2, ax, "{:.1f} MB", zero_label="No Build")
        
        fig.tight_layout()
        f3_path = figures_dir / f"image_size_comparison_{service}.png"
        plt.savefig(f3_path, dpi=300)
        plt.close()
        print(f" - [SUCCESS] Wrote Image Size Bloat plot to {f3_path}")

        # 4. Individual Smell Frequency Distribution
        smell_ids = [f"S{i:02d}" for i in range(1, 16)]
        model_codes = ["baseline", "m1", "m2", "m3", "m4"]
        model_colors = {
            "baseline": "#d97706", # amber baseline control
            "m1": "#94a3b8",        # slate gray
            "m2": "#38bdf8",        # sky blue
            "m3": "#1d4ed8",        # steel blue
            "m4": "#0f172a"         # midnight blue
        }
        
        counts = {m: [] for m in model_codes}
        for s_code in smell_ids:
            for m in model_codes:
                m_df = s_df.filter(pl.col("model_code") == m)
                if s_code in m_df.columns:
                    cnt = m_df[s_code].sum() or 0
                else:
                    cnt = 0
                counts[m].append(cnt)
                
        fig, ax = plt.subplots(figsize=(10, 5.5))
        bottoms = np.zeros(len(smell_ids))
        
        for m in model_codes:
            ax.bar(
                smell_ids,
                counts[m],
                bottom=bottoms,
                label=model_names_map[m],
                color=model_colors[m],
                edgecolor="#1e293b",
                linewidth=0.5,
                alpha=0.9
            )
            bottoms += np.array(counts[m])
            
        ax.set_ylabel("Occurrence Count Across Service Files", fontsize=11, fontweight="bold")
        ax.set_xlabel("Dockerfile Smell Codes (S01 to S15)", fontsize=11, fontweight="bold")
        ax.set_title(f"Individual Smell Code Distribution - {service_title}", fontsize=12, fontweight="bold", pad=15)
        ax.grid(axis="y", linestyle="--", alpha=0.5)
        
        max_height = max(list(bottoms) + [5])
        ax.set_ylim(0, max_height * 1.2)
        ax.legend(title="Model Providers & Baseline", frameon=True, facecolor="white", edgecolor="#e2e8f0")
        
        for idx_b, total_val in enumerate(bottoms):
            if total_val > 0:
                ax.annotate(f"{int(total_val)}",
                            xy=(idx_b, total_val),
                            xytext=(0, 3),
                            textcoords="offset points",
                            ha="center", va="bottom", fontsize=10, fontweight="bold")
            
        fig.tight_layout()
        f4_path = figures_dir / f"smells_distribution_{service}.png"
        plt.savefig(f4_path, dpi=300)
        plt.close()
        print(f" - [SUCCESS] Wrote Smell Frequency Distribution plot to {f4_path}")

        # 5. Hadolint Linter Warnings
        hadolint_means = {cond: [] for cond in conditions}
        hadolint_sems = {cond: [] for cond in conditions}
        for cond in conditions:
            for m in models:
                m_cond_df = s_df.filter((pl.col("model_code") == m) & (pl.col("condition") == cond))
                vals = m_cond_df["hadolint_total_findings"].drop_nulls().to_numpy()
                mean_h = np.mean(vals) if len(vals) > 0 else 0.0
                sem_h = np.std(vals, ddof=1) / np.sqrt(len(vals)) if len(vals) > 1 else 0.0
                hadolint_means[cond].append(mean_h)
                hadolint_sems[cond].append(sem_h)
                
        fig, ax = plt.subplots(figsize=(8, 5))
        rects1 = ax.bar([i - width/2 for i in x], hadolint_means["metadata-only"], width, yerr=hadolint_sems["metadata-only"], label="Metadata-Only", color=color_meta, error_kw=dict(capsize=4, ecolor="#475569", elinewidth=1.2))
        rects2 = ax.bar([i + width/2 for i in x], hadolint_means["repository-aware"], width, yerr=hadolint_sems["repository-aware"], label="Repository-Aware", color=color_repo, error_kw=dict(capsize=4, ecolor="#1e3a8a", elinewidth=1.2))
        
        ax.set_ylabel("Mean Hadolint Warnings Count", fontsize=11, fontweight="bold")
        ax.set_xlabel("Model Provider & Identifier", fontsize=11, fontweight="bold")
        ax.set_title(f"Mean Hadolint Warnings - {service_title}", fontsize=12, fontweight="bold", pad=15)
        ax.set_xticks(x)
        ax.set_xticklabels([model_names_map[m] for m in models], fontsize=10, fontweight="bold")
        max_h_val = max(max(hadolint_means["metadata-only"]), max(hadolint_means["repository-aware"]), base_metrics.get("hadolint_warnings", 0.0), 5)
        ax.set_ylim(0, max_h_val * 1.2)
        ax.axhline(y=base_metrics.get("hadolint_warnings", 0.0), color="#d97706", linestyle="--", linewidth=1.5, label="Human Baseline Control")
        ax.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0")
        ax.grid(axis="y", linestyle="--", alpha=0.5)
        autolabel_float(rects1, ax, "{:.1f}")
        autolabel_float(rects2, ax, "{:.1f}")
        
        fig.tight_layout()
        f5_path = figures_dir / f"hadolint_findings_{service}.png"
        plt.savefig(f5_path, dpi=300)
        plt.close()
        print(f" - [SUCCESS] Wrote Hadolint Warnings Count plot to {f5_path}")

        # 6. Grype vs Trivy Vulnerability Findings
        grype_means = []
        grype_sems = []
        trivy_means = []
        trivy_sems = []
        plot_labels = []
        
        for m in models:
            m_df = s_df.filter(pl.col("model_code") == m)
            g_vals = m_df["grype_total_vulns"].drop_nulls().to_numpy()
            t_vals = m_df["trivy_total_vulns"].drop_nulls().to_numpy()
            
            mean_g = np.mean(g_vals) if len(g_vals) > 0 else 0.0
            sem_g = np.std(g_vals, ddof=1) / np.sqrt(len(g_vals)) if len(g_vals) > 1 else 0.0
            
            mean_t = np.mean(t_vals) if len(t_vals) > 0 else 0.0
            sem_t = np.std(t_vals, ddof=1) / np.sqrt(len(t_vals)) if len(t_vals) > 1 else 0.0
            
            grype_means.append(mean_g)
            grype_sems.append(sem_g)
            trivy_means.append(mean_t)
            trivy_sems.append(sem_t)
            plot_labels.append(model_names_map[m])
            
        fig, ax = plt.subplots(figsize=(8, 5))
        rects1 = ax.bar([i - width/2 for i in range(len(models))], grype_means, width, yerr=grype_sems, label="Grype Scanner", color="#38bdf8", error_kw=dict(capsize=4, ecolor="#0369a1", elinewidth=1.2))
        rects2 = ax.bar([i + width/2 for i in range(len(models))], trivy_means, width, yerr=trivy_sems, label="Trivy Scanner", color="#1e40af", error_kw=dict(capsize=4, ecolor="#1e3a8a", elinewidth=1.2))
        
        ax.set_ylabel("Mean Detected Vulnerabilities Count", fontsize=11, fontweight="bold")
        ax.set_xlabel("Model Provider & Identifier", fontsize=11, fontweight="bold")
        ax.set_title(f"Vulnerability Findings (Grype vs Trivy) - {service_title}", fontsize=12, fontweight="bold", pad=15)
        ax.set_xticks(range(len(models)))
        ax.set_xticklabels(plot_labels, fontsize=10, fontweight="bold")
        max_vuln_val = max(grype_means + trivy_means + [base_metrics.get("grype_vulns", 0.0), base_metrics.get("trivy_vulns", 0.0), 5])
        ax.set_ylim(0, max_vuln_val * 1.25)
        ax.axhline(y=base_metrics.get("grype_vulns", 0.0), color="#0284c7", linestyle="--", linewidth=1.2, label="Grype Human Baseline")
        ax.axhline(y=base_metrics.get("trivy_vulns", 0.0), color="#1e3a8a", linestyle="--", linewidth=1.2, label="Trivy Human Baseline")
        ax.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0")
        ax.grid(axis="y", linestyle="--", alpha=0.5)
        autolabel_float(rects1, ax, "{:.1f}", zero_label="No Scan")
        autolabel_float(rects2, ax, "{:.1f}", zero_label="No Scan")
        
        fig.tight_layout()
        f6_path = figures_dir / f"scanner_vulnerabilities_{service}.png"
        plt.savefig(f6_path, dpi=300)
        plt.close()
        print(f" - [SUCCESS] Wrote Vulnerability Findings plot to {f6_path}")

    print("\n[SUCCESS] All per-service visual plots successfully generated in latex/generated/figures_per_service/")
    sys.exit(0)

if __name__ == "__main__":
    run_per_service_plotting()
