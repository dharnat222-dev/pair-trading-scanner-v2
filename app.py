import streamlit as st
import subprocess
import os
import sys

st.set_page_config(
    page_title="Pair Trading Scanner",
    page_icon="📈",
    layout="wide"
)

st.title("📈 Professional Pair Trading Scanner")
st.success("✅ Website is Running Successfully!")

st.write("Click the button below to run the scanner.")

if st.button("🚀 Run Scanner"):

    with st.spinner("Running Scanner... Please wait..."):

        result = subprocess.run(
            [sys.executable, "scanner.py"],
            capture_output=True,
            text=True
        )

        st.subheader("Console Output")

        if result.stdout:
            st.code(result.stdout)

        if result.returncode == 0:
            st.success("✅ Scanner Completed Successfully!")

            if os.path.exists("output"):
                st.subheader("📂 Download Reports")

                for file in os.listdir("output"):
                    path = os.path.join("output", file)

                    with open(path, "rb") as f:
                        st.download_button(
                            label=f"⬇️ {file}",
                            data=f,
                            file_name=file,
                            mime="application/octet-stream"
                        )
        else:
            st.error("❌ Scanner Failed")

            if result.stderr:
                st.code(result.stderr)