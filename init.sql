-- Criar e selecionar o banco de dados
CREATE DATABASE IF NOT EXISTS `chat_system` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `chat_system`;

-- 1. Tabela de Usuários
CREATE TABLE IF NOT EXISTS `users` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `username` VARCHAR(50) UNIQUE NOT NULL,
    `password_hash` VARCHAR(255) NOT NULL,
    `email` VARCHAR(100),
    `full_name` VARCHAR(100),
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `last_seen` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `is_online` BOOLEAN DEFAULT FALSE,
    `last_ip` VARCHAR(45),
    `user_agent` TEXT,
    `auto_login_token` VARCHAR(255),
    `token_expires` TIMESTAMP NULL DEFAULT NULL,
    `is_admin` BOOLEAN DEFAULT FALSE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2. Tabela de Mensagens
CREATE TABLE IF NOT EXISTS `messages` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `from_user` VARCHAR(50) NOT NULL,
    `to_user` VARCHAR(50) NULL,
    `room_name` VARCHAR(50) NULL,
    `message` TEXT NOT NULL,
    `timestamp` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `file_path` VARCHAR(255),
    `file_name` VARCHAR(255),
    `file_size` BIGINT DEFAULT 0,
    `mime_type` VARCHAR(100),
    `message_type` ENUM('text', 'file', 'image', 'video', 'audio') DEFAULT 'text',
    `is_read` BOOLEAN DEFAULT FALSE,
    INDEX `idx_room` (`room_name`),
    INDEX `idx_from_user` (`from_user`),
    INDEX `idx_to_user` (`to_user`),
    INDEX `idx_messages_room_id` (`room_name`, `id`),
    INDEX `idx_messages_dm_users` (`from_user`, `to_user`, `id`),
    CONSTRAINT `fk_messages_from_user` FOREIGN KEY (`from_user`) REFERENCES `users` (`username`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3. Tabela de Salas
CREATE TABLE IF NOT EXISTS `rooms` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `name` VARCHAR(50) UNIQUE NOT NULL,
    `created_by` VARCHAR(50) NOT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `is_private` BOOLEAN DEFAULT FALSE,
    `password_hash` VARCHAR(255),
    `description` TEXT,
    CONSTRAINT `fk_rooms_created_by` FOREIGN KEY (`created_by`) REFERENCES `users` (`username`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 4. Tabela de Membros das Salas
CREATE TABLE IF NOT EXISTS `room_members` (
    `room_id` INT NOT NULL,
    `username` VARCHAR(50) NOT NULL,
    `joined_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `role` ENUM('admin', 'moderator', 'member') DEFAULT 'member',
    PRIMARY KEY (`room_id`, `username`),
    CONSTRAINT `fk_room_members_room` FOREIGN KEY (`room_id`) REFERENCES `rooms` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_room_members_user` FOREIGN KEY (`username`) REFERENCES `users` (`username`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 5. Tabela de Códigos de Recuperação
CREATE TABLE IF NOT EXISTS `recovery_codes` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `email` VARCHAR(100) NOT NULL,
    `code` VARCHAR(6) NOT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `expires_at` TIMESTAMP NOT NULL,
    `used` BOOLEAN DEFAULT FALSE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 6. Tabela de Logs de Segurança
CREATE TABLE IF NOT EXISTS `security_logs` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `username` VARCHAR(50) NULL,
    `ip` VARCHAR(45) NOT NULL,
    `event_type` ENUM('login', 'logout', 'failed_login', 'recovery_request', 'password_change', 'register') NOT NULL,
    `details` TEXT,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 7. Tabela de Eventos da Agenda
CREATE TABLE IF NOT EXISTS `user_events` (
    `id` VARCHAR(16) PRIMARY KEY,
    `username` VARCHAR(50) NOT NULL,
    `title` VARCHAR(120) NOT NULL,
    `event_date` DATE NULL,
    `event_time` TIME NULL,
    `discipline` VARCHAR(60) NULL,
    `description` TEXT,
    `reminder` INT DEFAULT 0,
    `done` BOOLEAN DEFAULT FALSE,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX `idx_events_user` (`username`),
    CONSTRAINT `fk_user_events_user` FOREIGN KEY (`username`) REFERENCES `users` (`username`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 8. Tabela de Disciplinas
CREATE TABLE IF NOT EXISTS `user_disciplines` (
    `id` VARCHAR(16) PRIMARY KEY,
    `username` VARCHAR(50) NOT NULL,
    `name` VARCHAR(80) NOT NULL,
    `professor` VARCHAR(80),
    `color` VARCHAR(7) DEFAULT '#4facfe',
    `schedule` VARCHAR(80),
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX `idx_disc_user` (`username`),
    CONSTRAINT `fk_user_disciplines_user` FOREIGN KEY (`username`) REFERENCES `users` (`username`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 9. Tabela de Perfis de Usuário
CREATE TABLE IF NOT EXISTS `user_profiles` (
    `username` VARCHAR(50) PRIMARY KEY,
    `display_name` VARCHAR(60),
    `photo_base64` LONGTEXT,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT `fk_user_profiles_user` FOREIGN KEY (`username`) REFERENCES `users` (`username`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ========================================================
-- INSERÇÃO DE DADOS INICIAIS
-- Hashes SHA-256 iniciais (migrados transparentemente para PBKDF2 no primeiro login):
-- admin123 -> 240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9
-- demo123  -> d3ad9315b7be5dd53b31a273b3b3aba5defe700808305aa16a3062b76658a791
-- ========================================================

-- Inserir usuário Admin
INSERT IGNORE INTO `users` (`username`, `password_hash`, `email`, `full_name`, `is_admin`)
VALUES ('admin', '240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9', 'admin@chat.com', 'Administrador', TRUE);

-- Criar Sala Geral
INSERT IGNORE INTO `rooms` (`name`, `created_by`, `description`)
VALUES ('geral', 'admin', 'Sala geral de conversas');

-- Adicionar Admin como Admin da Sala Geral
INSERT IGNORE INTO `room_members` (`room_id`, `username`, `role`)
SELECT `id`, 'admin', 'admin' FROM `rooms` WHERE `name` = 'geral';

-- Inserir usuário Demo
INSERT IGNORE INTO `users` (`username`, `password_hash`, `email`, `full_name`, `is_admin`)
VALUES ('demo', 'd3ad9315b7be5dd53b31a273b3b3aba5defe700808305aa16a3062b76658a791', 'demo@chat.com', 'Usuário Demo', FALSE);

-- Adicionar Demo como Membro da Sala Geral
INSERT IGNORE INTO `room_members` (`room_id`, `username`, `role`)
SELECT `id`, 'demo', 'member' FROM `rooms` WHERE `name` = 'geral';
