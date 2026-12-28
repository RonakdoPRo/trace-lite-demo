"""TRACE Lite — one local server, one evaluated journal per browser session."""

import streamlit as st

from trace_lite import ui
from trace_lite.analysis import analyze
from trace_lite.data import DEMO, InvalidCSV
from trace_lite.export import account_csv
from trace_lite.formats import STYLES, MappingNeeded
from trace_lite.graph import neighborhood
from trace_lite.plots import network_plot

st.set_page_config(
    page_title="TRACE Lite · Анализ переводов",
    layout="wide",
    page_icon=ui.read("icon.svg"),
)
st.html(f"<style>{ui.host_styles()}</style>")
state = st.session_state


def use_journal(payload, name, example=False, mapping=None, experimental=False):
    # Replace the active session only once the entire file has passed validation.
    demo = example or payload == DEMO.read_bytes()
    result = analyze(payload, mapping=mapping, experimental=experimental)
    data = ui.display_data(result, demo)
    revision = state.get("revision", 0) + 1
    state.update(
        result=result,
        revision=revision,
        journal=dict(data, source=name, demo=demo, revision=revision),
    )


@st.dialog("Загрузить CSV")
def choose_file(initial=False):
    st.write("Только синтетические переводы. Файл обрабатывается на этом компьютере.")
    pilot = st.checkbox(
        "Экспериментальная нейросеть",
        value=initial,
        key=f"pilot-{state.revision}",
        help="Сеть отдельно оценивает каждый перевод. Для очереди и экспорта выбирается больший балл. Для конкурсного файла оставьте выключенной.",
    )
    file = st.file_uploader(
        "Журнал переводов",
        type="csv",
        max_upload_size=5,
        label_visibility="collapsed",
        key=f"file-{state.revision}",
    )
    demo = st.button("Открыть конкурсный пример", type="primary", width="stretch")
    if demo or file is not None:
        try:
            if demo:
                use_journal(
                    DEMO.read_bytes(), "transactions.csv", True, experimental=pilot
                )
            else:
                use_journal(file.getvalue(), file.name, experimental=pilot)
            st.rerun()
        except MappingNeeded as err:
            st.warning(str(err))
            options = err.options
            with st.form("columns-" + file.file_id):
                st.write(
                    "Сопоставьте поля с заголовками файла. Первые четыре поля обязательны."
                )
                names = ["—", *options["headers"]]
                mapping = {}
                for key, label in options["labels"].items():
                    selected = int(options["auto"].get(key, -1)) + 1
                    i = st.selectbox(
                        label,
                        range(len(names)),
                        index=selected,
                        format_func=lambda i: names[i],
                        key=f"{file.file_id}-{key}",
                    )
                    if i:
                        mapping[key] = i - 1
                if st.form_submit_button("Открыть журнал"):
                    try:
                        use_journal(
                            file.getvalue(),
                            file.name,
                            mapping=mapping,
                            experimental=pilot,
                        )
                        st.rerun()
                    except InvalidCSV as problem:
                        st.error(str(problem))
        except InvalidCSV as err:
            st.error(str(err))
    with st.expander("Шаблоны CSV"):
        st.write(
            "Нужны время, отправитель, получатель и сумма в тенге. Если столбца ID нет, приложение создаст идентификаторы."
        )
        for code, title in STYLES.items():
            path = DEMO.parent / "templates" / (code + ".csv")
            left, right = st.columns([3, 1])
            if left.button(title, width="stretch"):
                use_journal(path.read_bytes(), path.name, experimental=pilot)
                st.rerun()
            right.download_button(
                "Скачать",
                path.read_bytes(),
                path.name,
                "text/csv",
                key="tpl-" + code,
                on_click="ignore",
            )
        st.download_button(
            "Скачать transactions.csv",
            DEMO.read_bytes(),
            "transactions.csv",
            "text/csv",
            on_click="ignore",
        )


@st.dialog("Связи счёта", width="large")
def network(account, selected):
    result = state.result
    tx = result.transactions
    options = list(result.accounts.index)
    left, right = st.columns([2, 1])
    focus = left.selectbox("Счёт в центре", options, index=options.index(account))
    hops = right.radio(
        "Глубина",
        [1, 2],
        format_func=lambda n: "1 шаг" if n == 1 else "2 шага",
        horizontal=True,
    )
    graph = neighborhood(result.graph, focus, hops)
    row = result.accounts.loc[focus]
    st.write(f"**{row.level} риск, {row.risk_score} из 100.**")
    st.text(row.reasons[0])
    st.caption(f"Счетов {len(graph)}   /   Переводов {graph.number_of_edges()}")
    st.plotly_chart(
        network_plot(result, graph, focus, [selected] if selected else []),
        theme=None,
        config={"displaylogo": False, "scrollZoom": False},
    )
    st.caption("Низкий 0–39   /   Средний 40–69   /   Высокий 70–100")
    ids = [tid for _, _, tid in graph.edges(keys=True)]
    edges = tx.loc[ids].sort_values("timestamp")
    show = edges[
        [
            "transaction_id",
            "timestamp",
            "sender_account",
            "receiver_account",
            "amount",
            "risk_score",
            "level",
        ]
    ].copy()
    show["amount"] = show.amount.astype(float)
    show.columns = ["ID", "Время", "Откуда", "Куда", "Сумма, ₸", "Балл", "Риск"]
    st.dataframe(show, hide_index=True)
    st.download_button(
        "Скачать отчёт по счёту",
        account_csv(result, focus),
        "account-report.csv",
        "text/csv",
        on_click="ignore",
    )


@st.dialog("Отчёт по счёту")
def report(account):
    r = state.result
    ac = r.accounts.loc[account]
    st.subheader(account)
    st.text(f"Входящих {ac.in_n}, исходящих {ac.out_n}.")
    st.write(
        "В CSV войдут обороты, список контрагентов, все переводы и объяснения оценок."
    )
    st.download_button(
        "Скачать отчёт по счёту",
        account_csv(r, account),
        "account-report.csv",
        "text/csv",
        type="primary",
        width="stretch",
        on_click="ignore",
    )


state.setdefault("revision", 0)
state.setdefault("journal", ui.empty_data())

workspace = ui.register()
event = workspace(data=state.journal, key="studio", on_request_change=lambda: None)
cmd = event.get("request") or {}
if cmd.get("type") == "upload":
    choose_file(bool(cmd.get("experimental")))
elif cmd.get("type") == "example":
    use_journal(
        DEMO.read_bytes(),
        "transactions.csv",
        True,
        experimental=bool(cmd.get("experimental")),
    )
    st.rerun()
elif cmd.get("type") == "reset":
    state.pop("result", None)
    state.revision += 1
    state.journal = ui.empty_data(state.revision)
    st.rerun()
elif "result" in state and cmd.get("account") in state.result.accounts.index:
    if cmd.get("type") == "network":
        network(cmd["account"], cmd.get("selected"))
    if cmd.get("type") == "report":
        report(cmd["account"])
