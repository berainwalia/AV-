st.subheader("📊 Volume & Volume % (Daily, 5m, 10m, 15m, 30m, 1h, 4h)")
        vol_cols = [
            "Stock", "Sector", "Signal",
            "Daily Vol", "Daily Vol %",
            "5m Vol", "5m Vol %",
            "10m Vol", "10m Vol %",
            "15m Vol", "15m Vol %",
            "30m Vol", "30m Vol %",
            "1h Vol", "1h Vol %",
            "4h Vol", "4h Vol %",
        ]
        vol_view = view_t2[[c for c in vol_cols if c in view_t2.columns]].copy()
        vol_num_cols = [c for c in vol_view.columns if c.endswith(" Vol")]
        vol_pct_cols = [c for c in vol_view.columns if c.endswith(" Vol %")]

        vol_col_cfg = {
            c: st.column_config.NumberColumn(c, format="%d") for c in vol_num_cols
        }
        for c in vol_pct_cols:
            vol_col_cfg[c] = st.column_config.NumberColumn(c, format="%+.2f%%")

        st.dataframe(
            vol_view,
            column_config=vol_col_cfg,
            use_container_width=True,
            height=400,
            hide_index=True,
        )
