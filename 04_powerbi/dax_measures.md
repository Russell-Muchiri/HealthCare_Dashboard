[ID]	[Name]	[Table]	[Description]	[DataType]	[Expression]	[FormatString]	[IsHidden]	[State]	[KPIID]	[IsSimpleMeasure]	[DisplayFolder]	[DetailRowsDefinition]	[DataCategory]	[FormatStringDefinition]	[LineageTag]
7022	Total Admissions	_Measures		Integer	
COUNTROWS('fact_admissions_enriched')		false	Valid		false				"0"	be93c7ce-7c5c-4b10-be9e-1cafc55061b2
7024	Total Patients	_Measures		Integer	
DISTINCTCOUNT('fact_admissions_enriched'[patient_id])		false	Valid		false				"0"	aed08eb7-994a-4bc3-b7ef-5c7211477450
7026	Total Breaches	_Measures		Integer	
SUM('fact_admissions_enriched'[breach_flag])		false	Valid		false				"0"	9d6ca537-fb62-4f80-ae78-ff66fea46a4a
7028	Breach Rate %	_Measures		Number	
DIVIDE(
    [Total Breaches],
    [Total Admissions],
    0
) * 100		false	Valid		false					c3516a25-17e1-4797-a15c-2f83f8db9f1a
7033	Avg Wait Time (mins)	_Measures		Number	
AVERAGE(fact_admissions_enriched[wait_time_mins])		false	Valid		false					04568595-f3df-4acc-a886-d72701cd8fe2
7038	Median Wait Time	_Measures		Number	
MEDIANX(
    fact_admissions_enriched,
    fact_admissions_enriched[wait_time_mins]
)		false	Valid		false					b5863506-e4d6-4ba1-8702-6f64f281f1e2
7041	P95 Wait Time	_Measures		Number	
PERCENTILEX.INC(
    fact_admissions_enriched,
    fact_admissions_enriched[wait_time_mins],
    0.95
)		false	Valid		false					b8ce04bb-f387-44b9-88e2-f74cdafbc689
7044	Avg LOS (hrs)	_Measures		Number	
AVERAGE( fact_admissions_enriched[length_of_stay_hrs] )		false	Valid		false					3697a870-7cca-4f06-8ce8-2cb761bbc1ed
7047	Avg LOS (days)	_Measures		Number	
DIVIDE( [Avg LOS (hrs)], 24 )		false	Valid		false					088981e2-7c11-499f-b664-8c30c8bdd067
7050	LOS > 48hrs Count	_Measures		Integer	
CALCULATE(
    COUNTROWS( fact_admissions_enriched ),
    fact_admissions_enriched[length_of_stay_hrs] > 48
)		false	Valid		false				"0"	1798433d-59bd-4091-9e07-a31d660bec90
7052	Rolling 7D Avg Wait	_Measures		Number	
AVERAGEX(
    DATESINPERIOD(
        dim_dates[full_date],
        LASTDATE( dim_dates[full_date] ),
        -7,
        DAY
    ),
    [Avg Wait Time (mins)]
)		false	Valid		false					2efea19d-2e1a-4004-9465-7fcdcf63918f
7055	MoM Wait Change	_Measures		Number	
VAR CurrentMonth =
    [Avg Wait Time (mins)]

VAR PrevMonthValue =
    CALCULATE(
        [Avg Wait Time (mins)],
        DATEADD(
            dim_dates[full_date],
            -1,
            MONTH
        )
    )

RETURN
    IF(
        NOT ISBLANK(PrevMonthValue),
        CurrentMonth - PrevMonthValue,
        BLANK()
    )		false	Valid		false					e4debcde-d708-4ca8-afad-56fbf1c0f050
7058	MoM Wait Label	_Measures		Text	
VAR Change = [MoM Wait Change]
RETURN
    IF(
        ISBLANK( Change ), "—",
        IF( Change > 0,
            "▲ " & FORMAT( ABS(Change), "0.0" ) & " mins",
            "▼ " & FORMAT( ABS(Change), "0.0" ) & " mins"
        )
    )
		false	Valid		false					e19ac2f0-057b-48da-bd00-436ad302ad39
7060	YTD Admissions	_Measures		Integer	
TOTALYTD(
    COUNTROWS( fact_admissions_enriched ),
    dim_dates[full_date]
)		false	Valid		false				"0"	b8470bb7-991c-44e5-a06f-fc97db4a9240
7062	Dept RAG Status	_Measures		Text	
VAR BreachPct = [Breach Rate %]
RETURN
    SWITCH(
        TRUE(),
        BreachPct >= 20, "Red",
        BreachPct >= 10, "Amber",
        "Green"
    )		false	Valid		false					b7053373-fba5-4049-a861-97383d3473d6
7064	Wait RAG Label	_Measures		Text	
SWITCH(
    [Wait RAG Numeric],
    3, "Red",
    2, "Amber",
    1, "Green"
)		false	Valid		false					9cebadb3-f431-4348-b618-9567dd940610
7066	Occupancy RAG	_Measures		Text	
VAR OccRate =
    DIVIDE(
        COUNTROWS( fact_admissions_enriched ),
        SELECTEDVALUE( dim_departments[staffed_beds], 1 )
    )
RETURN
    SWITCH(
        TRUE(),
        OccRate >= 0.94, "Red",
        OccRate >= 0.85, "Amber",
        "Green"
    )		false	Valid		false					83852c42-c074-4c68-ae1f-2c6003790740
7068	Wait RAG Numeric	_Measures		Integer	
VAR AvgWait = [Avg Wait Time (mins)]

VAR Target =
    MAX(dim_departments[target_wait_mins])
    
VAR Ratio =
    DIVIDE(AvgWait, Target)

RETURN
    SWITCH(
        TRUE(),
        Ratio >= 1.0, 3,
        Ratio >= 0.80, 2,
        1
    )		false	Valid		false				"0"	878faffa-c77a-4118-8dd7-ba4d168d142b
7070	Breach RAG Numeric	_Measures		Integer	
VAR R = [Dept RAG Status]
RETURN
    SWITCH( R, "Green", 1, "Amber", 2, "Red", 3, 0 )		false	Valid		false				"0"	d7c70ee1-1d7f-4666-8b52-8fbffde6d4da
7180	Wait vs Target	_Measures		Number	
[Avg Wait Time (mins)] - SELECTEDVALUE(dim_departments[target_wait_mins])		false	Valid		false					4dad6e3d-76e0-4502-a230-5443bd4c2745
7183	Breach Count	_Measures		Integer	
SUM('fact_admissions_enriched'[breach_flag])		false	Valid		false				"0"	a9279379-f745-43cf-b8c4-50ea105cd87f
