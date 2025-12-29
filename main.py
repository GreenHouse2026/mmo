import uuid
import hashlib
import os
from datetime import datetime
from typing import Optional

# Bibliotecas externas (Instalar via pip install)
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, String, Integer, BigInteger, Boolean, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from passlib.context import CryptContext

# ==========================================
# 1. CONFIGURAÇÃO DO BANCO DE DADOS
# ==========================================

# AQUI ESTÁ SUA SENHA INSERIDA. 
# VOCÊ PRECISA TROCAR O '[SEU-ID-DO-SUPABASE]' PELO CÓDIGO REAL DO SEU PROJETO.
# Exemplo do ID: 'db.oxhwbqsd...supabase.co'
# Geralmente o link no Supabase é: postgresql://postgres:[SENHA]@db.[ID].supabase.co:5432/postgres

DATABASE_URL = "https://zapqocjmukgdorxapuau.supabase.co"

# Cria a conexão
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ==========================================
# 2. MODELOS (TABELAS DO BANCO)
# ==========================================

class PlayerDB(Base):
    __tablename__ = "players"
    
    # Identificação
    id = Column(String, primary_key=True, index=True) # UUID
    username = Column(String, unique=True, index=True)
    password_hash = Column(String)
    
    # Habilidade Única (Seed)
    unique_skill_name = Column(String)
    unique_skill_rank = Column(String)

    # Progressão
    level = Column(Integer, default=1)
    exp = Column(BigInteger, default=0)
    current_floor = Column(Integer, default=1)
    
    # Status de Batalha
    hp_max = Column(Integer, default=100)
    hp_current = Column(Integer, default=100)
    mana_max = Column(Integer, default=50)
    mana_current = Column(Integer, default=50)
    
    # Economia
    gold = Column(BigInteger, default=0)
    conquest_points = Column(BigInteger, default=0) # Pontos de Mérito
    
    # Idle System
    last_login = Column(DateTime, default=datetime.utcnow)

# Cria as tabelas no banco se não existirem
Base.metadata.create_all(bind=engine)

# ==========================================
# 3. LÓGICA DO JOGO (GAME DESIGN)
# ==========================================

def gerar_habilidade_unica(player_uuid: str):
    """
    Usa o ID do jogador para definir o destino dele (Habilidade Fixa).
    Não existe sorte aqui, é matemática determinística.
    """
    # Lista de Habilidades possíveis e seus Ranks
    catalogo = [
        {"nome": "Corte Dimensional", "rank": "SS"},
        {"nome": "Necromancia", "rank": "S"},
        {"nome": "Olhos da Verdade", "rank": "A"},
        {"nome": "Regeneração Troll", "rank": "B"},
        {"nome": "Pele de Aço", "rank": "C"},
        {"nome": "Bola de Fogo", "rank": "D"},
        {"nome": "Soco Fortalecido", "rank": "F"},
        {"nome": "Ladrão de Mana", "rank": "A"},
        {"nome": "Invocação de Sombras", "rank": "S"},
        {"nome": "Mestre de Armas", "rank": "B"}
    ]
    
    # Converte UUID string para número
    hash_obj = hashlib.md5(player_uuid.encode())
    numero_destino = int(hash_obj.hexdigest(), 16)
    
    # Seleciona baseado no resto da divisão
    indice = numero_destino % len(catalogo)
    
    return catalogo[indice]

# ==========================================
# 4. API E ROTAS (O SERVIDOR)
# ==========================================

app = FastAPI(title="Tower Ascendant API")

# Configuração CORS (Para funcionar no Navegador/Celular)
origins = ["*"] # Em produção, troque "*" pelo link do seu site Vercel

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Utilitário de segurança de senha
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Dependência para pegar o banco de dados
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- SCHEMAS (O que o usuário envia) ---
class PlayerCreate(BaseModel):
    username: str
    password: str

class PlayerLogin(BaseModel):
    username: str
    password: str

# --- ROTA DE REGISTRO ---
@app.post("/register/")
def registrar_jogador(player: PlayerCreate, db: Session = Depends(get_db)):
    # 1. Verifica se usuário existe
    db_user = db.query(PlayerDB).filter(PlayerDB.username == player.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Usuário já existe na Torre.")

    # 2. Gera ID e Habilidade
    novo_id = str(uuid.uuid4())
    destino = gerar_habilidade_unica(novo_id)

    # 3. Cria o Jogador
    hashed_password = pwd_context.hash(player.password)
    novo_jogador = PlayerDB(
        id=novo_id,
        username=player.username,
        password_hash=hashed_password,
        unique_skill_name=destino["nome"],
        unique_skill_rank=destino["rank"],
        last_login=datetime.utcnow()
    )
    
    db.add(novo_jogador)
    db.commit()
    db.refresh(novo_jogador)
    
    return {
        "msg": "Registro completo. Bem-vindo à Torre.",
        "username": novo_jogador.username,
        "habilidade_despertada": f"{destino['nome']} (Rank {destino['rank']})",
        "player_id": novo_jogador.id
    }

# --- ROTA DE LOGIN ---
@app.post("/login/")
def login_jogador(dados: PlayerLogin, db: Session = Depends(get_db)):
    # 1. Busca usuário
    user = db.query(PlayerDB).filter(PlayerDB.username == dados.username).first()
    
    # 2. Verifica senha
    if not user or not pwd_context.verify(dados.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Credenciais inválidas")
    
    # 3. Atualiza hora do login (Para cálculo Idle no futuro)
    user.last_login = datetime.utcnow()
    db.commit()

    return {
        "msg": "Login realizado.",
        "player_id": user.id,
        "username": user.username,
        "andar_atual": user.current_floor
    }

# --- ROTA DE PERFIL (Carregar dados no jogo) ---
@app.get("/player/{player_id}")
def pegar_dados_jogador(player_id: str, db: Session = Depends(get_db)):
    user = db.query(PlayerDB).filter(PlayerDB.id == player_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Jogador não encontrado")
    
    return user

# Rota de teste simples para ver se o servidor está online
@app.get("/")
def home():
    return {"status": "Servidor da Torre Online", "versao": "1.0"}