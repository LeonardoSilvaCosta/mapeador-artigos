import datetime
import io
import json
import pandas as pd
import rispy
import streamlit as st
from google import genai

st.set_page_config(
    page_title="Automação de Revisão Sistemática",
    page_icon="🎓",
    layout="wide",
)

st.title("🎓 Mapeador Automático de Artigos Acadêmicos")
st.markdown(
    "Ferramenta para extrair metadados de arquivos `.ris`, cruzar com a nota Qualis e sintetizar resumos via IA."
)

# Sidebar - Configurações
st.sidebar.header("⚙️ Configurações")
api_key = st.sidebar.text_input(
    "Chave API do Google Gemini (Gratuito):",
    type="password",
    help="Obtenha sua chave gratuita no site Google AI Studio (aistudio.google.com)",
)
biblioteca = st.sidebar.text_input(
    "Nome da Biblioteca Virtual:", value="PubMed / Scopus"
)

# Uploads
st.subheader("1. Envie os arquivos")
col1, col2 = st.columns(2)

with col1:
    ris_file = st.file_uploader(
        "Upload do arquivo de artigos (.ris)", type=["ris"]
    )
with col2:
    qualis_file = st.file_uploader(
        "Upload da Tabela Qualis CAPES (.xlsx)", type=["xlsx"]
    )


def extrair_sintese(abstract, client):
    """Extrai Objetivo, Metodologia e Resultados do abstract usando Gemini."""
    if not abstract or len(str(abstract)) < 40:
        return {
            "objetivo": "Resumo indisponível/curto",
            "metodologia": "Resumo indisponível/curto",
            "resultados": "Resumo indisponível/curto",
        }

    prompt = f"""
    Sintetize do resumo acadêmico em português:
    1. Objetivo principal
    2. Metodologia utilizada
    3. Principais resultados

    Resumo: "{abstract}"

    Responda EXCLUSIVAMENTE em formato JSON puro:
    {{"objetivo": "...", "metodologia": "...", "resultados": "..."}}
    """
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
        return json.loads(response.text)
    except Exception:
        return {
            "objetivo": "Erro ao extrair",
            "metodologia": "Erro ao extrair",
            "resultados": "Erro ao extrair",
        }


# Botão de Execução
if st.button("🚀 Iniciar Mapeamento", type="primary"):
    if not ris_file or not qualis_file:
        st.warning("⚠️ Por favor, envie ambos os arquivos (.ris e .xlsx).")
        st.stop()

    if not api_key:
        st.error(
            "⚠️ Insira sua Chave de API do Gemini na barra lateral para prosseguir."
        )
        st.stop()

    try:
        client = genai.Client(api_key=api_key)
        data_acesso = datetime.date.today().strftime("%d/%m/%Y")

        # 1. Tratar Tabela Qualis
        with st.spinner("Processando tabela Qualis..."):
            df_qualis = pd.read_excel(qualis_file)
            df_qualis["ISSN_CLEAN"] = (
                df_qualis["ISSN"].astype(str).str.replace("-", "").str.strip()
            )
            df_qualis["TITULO_CLEAN"] = (
                df_qualis["Título"].astype(str).str.upper().str.strip()
            )

            qualis_issn_map = dict(
                zip(df_qualis["ISSN_CLEAN"], df_qualis["Estrato"])
            )
            qualis_title_map = dict(
                zip(df_qualis["TITULO_CLEAN"], df_qualis["Estrato"])
            )

        # 2. Ler RIS
        ris_bytes = ris_file.getvalue().decode("utf-8", errors="ignore")
        entries = rispy.loads(ris_bytes)

        st.subheader("2. Processando Artigos e Sintetizando com IA...")
        progress_bar = st.progress(0)
        status_text = st.empty()

        registros = []
        total = len(entries)

        for idx, entry in enumerate(entries):
            status_text.text(f"Analisando artigo {idx + 1} de {total}...")

            # Qualis Match
            issn_raw = entry.get("issn", "")
            issn_clean = str(issn_raw).replace("-", "").strip()
            revista = entry.get(
                "journal_name", entry.get("secondary_title", "N/A")
            )
            revista_clean = str(revista).upper().strip()

            qualis = qualis_issn_map.get(
                issn_clean,
                qualis_title_map.get(revista_clean, "Não encontrado"),
            )

            # Sintese IA
            sintese = extrair_sintese(entry.get("abstract", ""), client)

            # Metadados
            autores = ", ".join(entry.get("authors", []))
            keywords = ", ".join(entry.get("keywords", []))
            link = entry.get(
                "url", entry.get("doi", entry.get("primary_location", ""))
            )

            registros.append(
                {
                    "Nome da revista": revista,
                    "Qualis": qualis,
                    "ISSN": issn_raw,
                    "Ano de publicação": entry.get("year", ""),
                    "Descritores": keywords,
                    "Título do artigo": entry.get("title", ""),
                    "Autores": autores,
                    "Objetivo": sintese.get("objetivo", ""),
                    "Metodologia": sintese.get("metodologia", ""),
                    "Resultados": sintese.get("resultados", ""),
                    "Endereço eletrônico (link)": link,
                    "Biblioteca virtual": biblioteca,
                    "Data do acesso": data_acesso,
                }
            )
            progress_bar.progress((idx + 1) / total)

        status_text.text("Concluído!")

        # 3. Resultado Final
        df_final = pd.DataFrame(registros)

        st.subheader("3. Resultado do Mapeamento")
        st.dataframe(df_final)

        # Download Excel
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df_final.to_excel(writer, index=False)

        st.download_button(
            label="📥 Baixar Tabela em Excel (.xlsx)",
            data=buffer.getvalue(),
            file_name=f"mapeamento_artigos_{datetime.date.today()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
        )

    except Exception as e:
        st.error(f"Ocorreu um erro no processamento: {e}")
