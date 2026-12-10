-- Migration 0001: SQL mục 18.1 đặc tả v3.6, chép nguyên (dòng 3236–3810).
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS products (
    product_id          TEXT PRIMARY KEY,
    sku_code            TEXT NOT NULL,
    product_name        TEXT NOT NULL,
    brand               TEXT,
    category_path_json  TEXT,
    source_url          TEXT,
    product_profile_json TEXT NOT NULL,
    constraints_json    TEXT,
    region              TEXT DEFAULT 'VN',
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS product_claims (
    claim_id            TEXT PRIMARY KEY,
    product_id          TEXT NOT NULL REFERENCES products(product_id),
    claim_type          TEXT NOT NULL,
    claim_value         TEXT NOT NULL,
    source_url          TEXT,
    evidence_path       TEXT,
    verification_status TEXT NOT NULL,
    verified_at         DATETIME,
    expires_at          DATETIME,
    notes               TEXT
);

CREATE TABLE IF NOT EXISTS search_queries (
    query_id            TEXT PRIMARY KEY,
    product_id          TEXT NOT NULL REFERENCES products(product_id),
    query_text          TEXT NOT NULL,
    query_group         TEXT NOT NULL,
    region              TEXT,
    language            TEXT,
    intent              TEXT,
    provider_name       TEXT,
    result_count        INTEGER,
    unique_result_count INTEGER,
    precision_estimate  REAL,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS discovered_videos (
    video_id             TEXT PRIMARY KEY,
    canonical_url        TEXT NOT NULL,
    provider_name        TEXT,
    creator_id           TEXT,
    creator_name         TEXT,
    follower_count       INTEGER,
    caption              TEXT,
    hashtags_json        TEXT,
    mentioned_products_json TEXT,
    product_ids_json     TEXT,
    category_id          TEXT,
    category_level       INTEGER,
    sound_id             TEXT,
    duration_sec         REAL,
    posted_at            DATETIME,
    region               TEXT,
    language             TEXT,
    source_paths_json    TEXT,
    relevance_class      TEXT,
    relevance_score      REAL,
    trend_score          REAL,               -- thay viral_score của v3.2; giá trị của run gần nhất
    trend_label          TEXT,
    creative_transfer_score REAL,
    data_confidence      REAL,
    eval_label           TEXT,               -- nhãn theo phiên bản hồ sơ mới nhất
    cqi                  REAL,
    profile_version      TEXT,
    access_status        TEXT,
    media_rights_status  TEXT DEFAULT 'reference_only',
    download_status      TEXT DEFAULT 'none'
                         CHECK (download_status IN ('none','fetched','blocked','failed','deleted')),
    media_sha256         TEXT,
    media_fetched_at     DATETIME,
    media_deleted_at     DATETIME,
    transcript_text      TEXT,               -- lời thoại nguyên văn có mốc giây (S1); chỉ cho J3 và mục 17.6
    frame_phashes_json   TEXT,               -- mã băm khung hình; chỉ cho J3 và mục 17.6
    is_ad                INTEGER,
    is_brand_official    INTEGER DEFAULT 0,
    source_updated_at    DATETIME,
    duplicate_cluster_id TEXT,
    is_original          INTEGER DEFAULT 1,
    bao_hoa              INTEGER DEFAULT 0,
    first_seen_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_seen_at         DATETIME
);

CREATE TABLE IF NOT EXISTS video_search_hits (
    search_hit_id        TEXT PRIMARY KEY,
    query_id             TEXT NOT NULL REFERENCES search_queries(query_id),
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    provider_rank        INTEGER,
    provider_name        TEXT,
    discovered_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(query_id, video_id)
);

CREATE TABLE IF NOT EXISTS video_metric_snapshots (
    snapshot_id          TEXT PRIMARY KEY,
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    observed_at          DATETIME NOT NULL,
    discovery_run_id     TEXT,
    window_days          INTEGER,
    gmv                  REAL,
    orders               INTEGER,
    views                INTEGER,
    likes                INTEGER,
    comments             INTEGER,
    shares               INTEGER,
    saves                INTEGER,
    followers            INTEGER,
    ad_flag              INTEGER,
    ad_gmv               REAL,
    provider_name        TEXT,
    call_type            TEXT,               -- rank | list | detail
    raw_payload_path     TEXT
);

CREATE TABLE IF NOT EXISTS video_analyses (
    analysis_id          TEXT PRIMARY KEY,
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    transcript_path      TEXT,
    storyboard_path      TEXT,
    viral_formula_path   TEXT,
    analysis_json        TEXT NOT NULL,
    model_ref            TEXT,
    model_version        TEXT,
    confidence           REAL,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS creative_blueprints (
    blueprint_id         TEXT PRIMARY KEY,
    product_id           TEXT REFERENCES products(product_id),
    format_family        TEXT NOT NULL,
    recommended_pipeline TEXT,
    source_video_ids_json TEXT NOT NULL,
    category_id         TEXT,
    source_eval_json    TEXT,                -- eval_label, cqi, profile_version của từng video nguồn
    profile_status      TEXT,                -- preset | calibrated | production
    exploration         INTEGER DEFAULT 0,
    paid_reference      INTEGER DEFAULT 0,
    blueprint_mode      TEXT DEFAULT 'synthesized',   -- one_to_one | synthesized
    blueprint_json      TEXT NOT NULL,
    quality_score       REAL,
    actual_performance_score REAL,
    version             INTEGER DEFAULT 1,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS media_assets (
    asset_id             TEXT PRIMARY KEY,
    product_id           TEXT REFERENCES products(product_id),
    asset_type           TEXT NOT NULL,
    file_path            TEXT,
    source_url           TEXT,
    source_type          TEXT,
    owner                TEXT,
    license_type         TEXT,
    permission_reference TEXT,
    allowed_usage_json   TEXT,
    rights_status        TEXT NOT NULL,      -- owned | licensed | shop_owned | reference_only | permission_pending | restricted
    shop_id              TEXT,
    metadata_json        TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS clips (
    clip_id              TEXT PRIMARY KEY,
    asset_id             TEXT NOT NULL REFERENCES media_assets(asset_id),
    product_id           TEXT REFERENCES products(product_id),
    file_path            TEXT NOT NULL,
    start_ms             INTEGER NOT NULL,
    end_ms               INTEGER NOT NULL,
    duration_sec         REAL NOT NULL,
    width                INTEGER,
    height               INTEGER,
    fps                  REAL,
    action_vi            TEXT,
    shot_type            TEXT,
    role_tags_json       TEXT,
    objects_json         TEXT,
    visual_energy        TEXT,
    blur_score           REAL,
    focus_region_json    TEXT,
    has_clear_logo       INTEGER DEFAULT 0,
    has_text_on_screen   INTEGER DEFAULT 0,
    has_human_face       INTEGER DEFAULT 0,
    audio_policy         TEXT DEFAULT 'mute_original',
    tag_confidence       REAL,
    embedding_blob       BLOB,
    usage_count          INTEGER DEFAULT 0,
    last_used_at         DATETIME,
    review_status        TEXT DEFAULT 'pending',
    is_active            INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS characters (
    character_id         TEXT PRIMARY KEY,
    character_name       TEXT NOT NULL,
    character_bible_json TEXT NOT NULL,
    reference_assets_json TEXT NOT NULL,
    voice_profile_json   TEXT,
    identity_version     INTEGER DEFAULT 1,
    rights_status        TEXT NOT NULL,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS creative_genomes (
    genome_id            TEXT PRIMARY KEY,
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    pipeline_type        TEXT NOT NULL,
    generation           INTEGER NOT NULL,
    genome_hash          TEXT,
    parent_ids_json      TEXT,
    seed_blueprint_ids_json TEXT,
    genes_json           TEXT NOT NULL,
    mutation_history_json TEXT,
    operation            TEXT NOT NULL,
    fitness_pre          REAL,
    fitness_actual       REAL,
    fitness_vector_json  TEXT,
    status               TEXT NOT NULL,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS evolution_events (
    event_id             TEXT PRIMARY KEY,
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    generation           INTEGER NOT NULL,
    source_genome_ids_json TEXT NOT NULL,
    operation            TEXT NOT NULL,
    parameters_json      TEXT,
    child_genome_id      TEXT REFERENCES creative_genomes(genome_id),
    result_status        TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS production_runs (
    run_id               TEXT PRIMARY KEY,
    genome_id            TEXT NOT NULL REFERENCES creative_genomes(genome_id),
    variant_code         TEXT UNIQUE NOT NULL,
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    parent_run_id        TEXT,
    edit_plan_path       TEXT,
    output_mp4_path      TEXT,
    manifest_path        TEXT,
    total_duration_sec   REAL,
    critic_score         REAL,
    cqi                  REAL,
    technical_score      REAL,
    profile_id           TEXT,
    profile_version      TEXT,
    pre_publish_label    TEXT,               -- DANG | SUA | HUY
    repair_rounds        INTEGER DEFAULT 0,
    approved_by          TEXT,
    qa_status            TEXT,
    render_status        TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS performance_metrics (
    metric_id            TEXT PRIMARY KEY,
    run_id               TEXT NOT NULL REFERENCES production_runs(run_id),
    observed_at          DATETIME NOT NULL,
    account_id           TEXT,
    posted_at            DATETIME,
    impressions          INTEGER,
    views                INTEGER,
    retention_2s_pct     REAL,
    retention_3s_pct     REAL,
    retention_6s_pct     REAL,
    avg_watch_sec        REAL,
    completion_pct       REAL,
    likes                INTEGER,
    comments             INTEGER,
    shares               INTEGER,
    saves                INTEGER,
    product_clicks       INTEGER,
    ctr_pct              REAL,
    orders               INTEGER,
    conversion_pct       REAL,
    gmv                  REAL,
    commission           REAL,
    policy_status        TEXT,
    data_source          TEXT,
    distribution_type    TEXT,
    paid_spend           REAL,
    tiktok_video_id      TEXT,
    campaign_cpo_avg     REAL,               -- m: tổng chi ÷ tổng đơn của chiến dịch trong cửa sổ
    cost_per_order       REAL,
    roi                  REAL,
    result_label         TEXT,               -- CHUA_DU_DU_LIEU | KHONG_CAN | TOT_CHUYEN_DOI | TOT_CHU_Y | TRUNG_BINH | KEM
    sale_event           INTEGER DEFAULT 0,
    learning_excluded    INTEGER DEFAULT 0,
    metric_context_json  TEXT,
    notes                TEXT
);

CREATE TABLE IF NOT EXISTS experiments (
    experiment_id        TEXT PRIMARY KEY,
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    hypothesis           TEXT NOT NULL,
    variable_under_test  TEXT NOT NULL,
    control_genome_id    TEXT,
    status               TEXT NOT NULL,
    start_at             DATETIME,
    end_at               DATETIME,
    context_json         TEXT
);

-- Bảng bổ sung v3.3: Discovery & Evaluation

CREATE TABLE IF NOT EXISTS eval_profiles (
    profile_id           TEXT NOT NULL,
    version              TEXT NOT NULL,
    category_id          TEXT,
    preset               TEXT NOT NULL,
    status               TEXT NOT NULL,      -- preset | calibrated | production | retired
    axes_json            TEXT NOT NULL,
    alpha                REAL NOT NULL,
    cqi_threshold        REAL NOT NULL,
    gates_json           TEXT NOT NULL,
    criteria_json        TEXT NOT NULL,
    deductions_json      TEXT NOT NULL,
    asl_percentiles_json TEXT,
    calibration_json     TEXT,
    model_ref            TEXT,
    prompt_version       TEXT,
    change_note          TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (profile_id, version)
);

CREATE TABLE IF NOT EXISTS category_profiles (
    category_id          TEXT PRIMARY KEY,
    category_level       INTEGER NOT NULL,
    nhip                 TEXT NOT NULL,      -- nhanh | vua | cham
    w_days               INTEGER NOT NULL,
    refresh_hours        INTEGER NOT NULL,
    metric_chinh         TEXT NOT NULL,      -- ORD | GMV
    axes_json            TEXT NOT NULL,      -- T1..T4; T5 theo sản phẩm
    ads_json             TEXT,               -- roi_target, cpo_cut_multiplier, cut_bottom_pct, top_n_by_spend, eval_windows_days, khong_can_days
    eval_profile_id      TEXT,
    eval_profile_status  TEXT,
    t_peak_days          REAL,
    event_window         INTEGER DEFAULT 0,
    updated_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS discovery_runs (
    discovery_run_id     TEXT PRIMARY KEY,
    mode                 TEXT NOT NULL,      -- A | B
    status               TEXT NOT NULL,
    started_at           DATETIME,
    ended_at             DATETIME,
    targets_json         TEXT NOT NULL,
    configs_hash         TEXT,
    scoring_version      TEXT,
    eval_profile_versions_json TEXT,
    model_ref            TEXT,
    sources_json         TEXT,
    counts_json          TEXT,
    degraded             INTEGER DEFAULT 0,
    warnings_json        TEXT
);

CREATE TABLE IF NOT EXISTS trend_scores (
    discovery_run_id     TEXT NOT NULL REFERENCES discovery_runs(discovery_run_id),
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    cohort_key           TEXT NOT NULL,
    gpm                  REAL,
    vel_g                REAL,
    vel_o                REAL,
    vel_v                REAL,
    acc_g                REAL,
    acc_v                REAL,
    share_cat            REAL,
    eng                  REAL,
    reach                REAL,
    ad_share             REAL,
    s_sales              REAL,
    s_momentum           REAL,
    s_conf               REAL,
    trend_score          REAL,
    trend_pct            REAL,
    score_completeness   REAL,
    n_lan_do             INTEGER,
    trend_label          TEXT,
    list_membership_json TEXT,               -- top_trend | paid_trend | hook | watch | control
    conf_flag            TEXT,
    PRIMARY KEY (discovery_run_id, video_id)
);

CREATE TABLE IF NOT EXISTS video_features (
    video_id             TEXT NOT NULL REFERENCES discovered_videos(video_id),
    schema_version       TEXT NOT NULL,
    sample_role          TEXT NOT NULL,      -- top_trend | paid_trend | hook | control | product_lookup
    features_json        TEXT NOT NULL,
    d1_raw_path          TEXT,
    confidence           REAL,
    model_ref            TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (video_id, schema_version)
);

CREATE TABLE IF NOT EXISTS video_evals (
    eval_id              TEXT PRIMARY KEY,
    subject_type         TEXT NOT NULL,      -- scraped | own
    video_id             TEXT REFERENCES discovered_videos(video_id),
    genome_id            TEXT REFERENCES creative_genomes(genome_id),
    production_run_id    TEXT REFERENCES production_runs(run_id),
    profile_id           TEXT NOT NULL,
    profile_version      TEXT NOT NULL,
    profile_status       TEXT NOT NULL,
    gates_json           TEXT NOT NULL,
    gates_failed_json    TEXT,
    scores_json          TEXT NOT NULL,
    score_a              REAL,
    score_c              REAL,
    deductions_json      TEXT,
    cqi                  REAL,
    cqi_completeness     REAL,
    cqi_advisory         INTEGER DEFAULT 1,
    non_content_cause    TEXT,
    trend_score          REAL,
    trend_pct            REAL,
    eval_label           TEXT NOT NULL,
    paid_reference       INTEGER DEFAULT 0,
    reviewed_by          TEXT,
    scored_at            DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (profile_id, profile_version) REFERENCES eval_profiles(profile_id, version),
    CHECK ((subject_type = 'scraped' AND video_id IS NOT NULL)
        OR (subject_type = 'own' AND genome_id IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS cost_reports (
    discovery_run_id     TEXT PRIMARY KEY REFERENCES discovery_runs(discovery_run_id),
    period_from          DATETIME,
    period_to            DATETIME,
    fx_json              TEXT,
    plan_json            TEXT,
    credits_json         TEXT NOT NULL,
    llm_json             TEXT,
    usd_total            REAL,
    vnd_total            REAL,
    unit_cost_json       TEXT,
    manual_minutes_json  TEXT,
    budget_json          TEXT
);

CREATE TABLE IF NOT EXISTS shops (
    shop_id              TEXT PRIMARY KEY,
    shop_name            TEXT NOT NULL,
    owner                TEXT,
    main_category_id     TEXT,
    status               TEXT NOT NULL DEFAULT 'active',
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS channels (
    channel_id           TEXT PRIMARY KEY,
    shop_id              TEXT REFERENCES shops(shop_id),
    handle               TEXT NOT NULL,
    main_category_id     TEXT NOT NULL,
    category_level       INTEGER NOT NULL DEFAULT 1,
    cart_enabled         INTEGER NOT NULL DEFAULT 0,
    special_category_ok  INTEGER NOT NULL DEFAULT 0,   -- được đăng ngành T4 = Đặc biệt
    daily_post_cap       INTEGER NOT NULL DEFAULT 10 CHECK (daily_post_cap BETWEEN 1 AND 15),
    min_gap_minutes      INTEGER NOT NULL DEFAULT 30,
    post_window          TEXT,
    posting_route        TEXT NOT NULL DEFAULT 'P1',   -- P1 | P2
    status               TEXT NOT NULL DEFAULT 'active', -- active | paused | warned
    warnings_json        TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ad_accounts (
    ad_account_id        TEXT PRIMARY KEY,
    shop_id              TEXT NOT NULL REFERENCES shops(shop_id),
    report_access        INTEGER NOT NULL DEFAULT 0,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS publish_items (
    publish_id           TEXT PRIMARY KEY,
    production_run_id    TEXT NOT NULL REFERENCES production_runs(run_id),
    channel_id           TEXT NOT NULL REFERENCES channels(channel_id),
    product_id           TEXT NOT NULL REFERENCES products(product_id),
    status               TEXT NOT NULL,      -- queued | posted | failed | withdrawn | blocked_duplicate
    scheduled_at         DATETIME,
    posted_at            DATETIME,
    tiktok_video_id      TEXT,
    aigc_label_required  INTEGER NOT NULL DEFAULT 0,
    duplicate_check_json TEXT,
    approved_by          TEXT,
    posted_by            TEXT,
    UNIQUE (production_run_id)
);

CREATE TABLE IF NOT EXISTS calibration_runs (
    calibration_id       TEXT PRIMARY KEY,
    category_id          TEXT NOT NULL,
    period               TEXT NOT NULL,      -- yyyymm
    n_own_videos         INTEGER,
    hit_rate_by_label_json TEXT,
    auc_reference        REAL,
    auc_own              REAL,
    kappa_json           TEXT,
    trend_scoring_version_before TEXT,
    trend_scoring_version_after  TEXT,
    profile_version_before TEXT,
    profile_version_after  TEXT,
    source_gap_json      TEXT,               -- lệch GMV D1 so với D3
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS model_calls (
    call_id              TEXT PRIMARY KEY,
    task_id              TEXT NOT NULL,      -- L1..L10, V1..V3, E1, S1 (mục 11.9)
    model_ref            TEXT NOT NULL,      -- <provider>/<model>@<digest>
    prompt_version       TEXT,
    input_hash           TEXT NOT NULL,
    subject_ref          TEXT,               -- video_id | genome_id | run_id
    attempt              INTEGER NOT NULL DEFAULT 1,
    is_fallback          INTEGER NOT NULL DEFAULT 0,
    status               TEXT NOT NULL,      -- ok | repaired | failed | context_overflow | timeout
    tokens_in            INTEGER,
    tokens_out           INTEGER,
    latency_ms           INTEGER,
    cost_usd             REAL DEFAULT 0,
    error                TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
    CHECK (status IN ('ok', 'repaired', 'failed', 'context_overflow', 'timeout'))
);

CREATE TABLE IF NOT EXISTS model_qualifications (
    qualification_id     TEXT PRIMARY KEY,
    task_id              TEXT NOT NULL,
    model_key            TEXT NOT NULL,      -- khóa trong configs/models.yaml
    model_ref            TEXT NOT NULL,
    prompt_version       TEXT NOT NULL,
    golden_set           TEXT NOT NULL,      -- tests/golden/<task_id>/
    metrics_json         TEXT NOT NULL,
    passed               INTEGER NOT NULL,
    approved_by          TEXT,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_queries_product ON search_queries(product_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_videos_relevance ON discovered_videos(relevance_class, relevance_score DESC);
CREATE INDEX IF NOT EXISTS idx_search_hits_query ON video_search_hits(query_id);
CREATE INDEX IF NOT EXISTS idx_search_hits_video ON video_search_hits(video_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_video_time ON video_metric_snapshots(video_id, observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_clips_product_usage ON clips(product_id, is_active, usage_count);
CREATE INDEX IF NOT EXISTS idx_genomes_product_generation ON creative_genomes(product_id, generation);
CREATE INDEX IF NOT EXISTS idx_runs_genome ON production_runs(genome_id);
CREATE INDEX IF NOT EXISTS idx_metrics_run_time ON performance_metrics(run_id, observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_videos_category_trend ON discovered_videos(category_id, trend_score DESC);
CREATE INDEX IF NOT EXISTS idx_trend_scores_video ON trend_scores(video_id);
CREATE INDEX IF NOT EXISTS idx_trend_scores_label ON trend_scores(discovery_run_id, trend_label);
CREATE INDEX IF NOT EXISTS idx_video_evals_video ON video_evals(video_id, profile_version);
CREATE INDEX IF NOT EXISTS idx_video_evals_genome ON video_evals(genome_id);
CREATE INDEX IF NOT EXISTS idx_video_evals_label ON video_evals(profile_id, eval_label);
CREATE INDEX IF NOT EXISTS idx_eval_profiles_category ON eval_profiles(category_id, status);
CREATE INDEX IF NOT EXISTS idx_channels_category ON channels(main_category_id, status);
CREATE INDEX IF NOT EXISTS idx_publish_channel_day ON publish_items(channel_id, scheduled_at);
CREATE INDEX IF NOT EXISTS idx_publish_tiktok_video ON publish_items(tiktok_video_id);
CREATE INDEX IF NOT EXISTS idx_model_calls_task ON model_calls(task_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_model_calls_cache ON model_calls(task_id, model_ref, prompt_version, input_hash);
CREATE INDEX IF NOT EXISTS idx_model_qual_task ON model_qualifications(task_id, model_key, created_at DESC);
