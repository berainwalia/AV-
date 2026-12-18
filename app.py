

            base_l = filtered_losers_pool[ordered_t3_cols]

            losers_df = (

                base_l.assign(_rank=pd.to_numeric(base_l[loser_metric], errors="coerce").fillna(float("inf")))

                .sort_values(by="_rank", ascending=True, kind="mergesort")

                .drop(columns=["_rank"])

                .head(top_l_n)

                .reset_index(drop=True)

            )

            sort_l_col, asc_l = render_sort_controls(

                columns=list(losers_df.columns),

                default_col=loser_metric,

                key_prefix="tab3_losers",

            )

            losers_sorted = sort_dataframe_by_column(losers_df, sort_l_col, asc_l)

            render_scanner_table(

                losers_sorted,

                height=380,

                include_pct_cols=True,

                include_volume_cols=True,

                table_key="tab3_losers_table",

            )
