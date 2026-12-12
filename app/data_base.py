import os
from dotenv import load_dotenv
from supabase import create_client, Client
from postgrest.exceptions import APIError
from supabase_auth.types import AuthResponse

class DatabaseManager:

    def __init__(self):
        self.user_status : AuthResponse = None
        self._client: Client | None = None

    def connect_database(self) -> bool:

        if(self._client is not None):
            return True

        load_dotenv()

        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_ANON_KEY")

        try:
            self._client = create_client(url, key)
            print("Client created")
            return True
        except Exception as e:
            print(f"Database-client connection error: {e}")
            return False



    def signup(self, email : str, password : str) -> bool:

        if not self.connect_database():
            return False

        try :
            self.user_status = self._client.auth.sign_up({"email":email, "password": password})
            return True
        except Exception as e:
            print(f"Error in signup: {e}")
            return False


    def login(self, email : str, password : str) -> bool:
        if not self.connect_database():
            return False

        try:
            self.user_status = self._client.auth.sign_in_with_password({"email":email, "password": password})
            return True
        except Exception as e:
            print(f"Error in login: {e}")
            return False

    def relogin_tokenized(self, token : str) -> str | None:
        if not self.connect_database():
            return None
        try:
            if self._client.auth is None:
                return None

            self.user_status = self._client.auth.refresh_session(token)
            return self._client.auth.refresh_session(token).refresh_token
        except Exception as e:
            print(f"Error in relogin with token: {e}")
            return False

    def get_refresh_token(self) -> str | None:
        if self.user_status is None:
            return None
        return self.user_status.session.refresh_token


    def logged (self) -> bool:
        if self.user_status is None:
            return False
        return self.user_status.session.access_token is not None



    def get_select_database(self, table_name: str) -> list[dict]:
        try:
            res = self._client.table(table_name).select("*").execute()
            return res.data
        except APIError as e:
            print(f"Error en SELECT ({table_name}): {e.message}")
            return []

    def insert_rows_database(self, table_name: str, rows: dict | list[dict]) -> list[dict]:
        try:
            res = self._client.table(table_name).insert(rows).execute()
            return res.data
        except APIError as e:
            print(f"Error en INSERT ({table_name}): {e.message}")
            return []

    def delete_row_by_id(self, table_name: str, row_id: str) -> bool:
        try:
            res = self._client.table(table_name).delete().eq("id", row_id).execute()

            if not res.data:
                print(f"No se encontró ningún registro en {table_name} con id: {row_id}")
                return False

            print("Registro eliminado:", res.data[0])
            return True

        except APIError as e:
            print(f"Error al eliminar ({table_name}): {e.message}")
            return False

    def update_row_by_id(self, table_name: str, row_id: str, datos_nuevos: dict) -> dict | None:
        try:
            res = (
                self._client.table(table_name)
                .update(datos_nuevos)
                .eq("id", row_id)
                .execute()
            )

            if not res.data:
                print(f"No se encontró ningún registro en {table_name} con id: {row_id}")
                return None

            return res.data[0]

        except APIError as e:
            print(f"Error al actualizar ({table_name}): {e.message}")
            return None