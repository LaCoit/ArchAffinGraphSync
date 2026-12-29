// Pastas e ficheiros do job. C++17 puro: não depende da API do Archicad.
// As funções lançam std::runtime_error (mensagem em UTF-8) ou std::filesystem::filesystem_error.
#pragma once

#include <exception>
#include <filesystem>
#include <set>
#include <string>

namespace GraphicSync {

std::filesystem::path	PathFromUtf8 (const std::string& utf8);
std::string				PathToUtf8 (const std::filesystem::path& path);		// com '/'

// Onde fica o projeto de um .pln. Todos vivem em <utilizador>/GraphicSync, para o Affinity só precisar de autorização
// para essa pasta. Recusa caminhos não absolutos e ficheiros que não sejam .pln.
struct ProjectPlace {
	std::filesystem::path	directory;		// pode ainda não existir
	std::string				identity;		// o que se compara com addon-project-id.txt
	std::string				otherPln;		// não vazio: a pasta com este nome é de outro .pln; perguntar se é o mesmo projeto
	std::filesystem::path	alternative;	// a usar se não for, com hubIdentity
	std::string				hubIdentity;
};
ProjectPlace			LocateProject (const std::filesystem::path& userDirectory, const std::filesystem::path& plnFile);


// --- Identidade do projeto -------------------------------------------------------------------------------------------
// A API não documenta um GUID do projeto que se possa assumir estável, e o PLN não pode ser alterado. Por isso o
// ID é gerado uma vez e guardado em GraphicSync/addon-project-id.txt, junto com o nome do .pln que o criou.

enum class ProjectIdStatus {
	Missing,			// ainda não existe
	SamePln,			// criado por este .pln
	OtherPln,			// criado por outro .pln da mesma pasta: perguntar ao utilizador
	Invalid				// ficheiro estragado: não gerar outro ID em silêncio
};

struct ProjectId {
	ProjectIdStatus	status = ProjectIdStatus::Missing;
	std::string		id;
	std::string		plnName;
	bool			busy = false;	// Invalid porque outro programa tem o ficheiro aberto
};

ProjectId	ReadProjectId (const std::filesystem::path& projectDirectory, const std::string& currentPlnName);
void		WriteProjectId (const std::filesystem::path& projectDirectory, const std::string& id, const std::string& plnName);


// --- Staging ---------------------------------------------------------------------------------------------------------

// Cria <projectDirectory>/.staging/<jobId> e devolve-a. Recusa links simbólicos e jobs que já existam.
std::filesystem::path	CreateJobDirectory (const std::filesystem::path& projectDirectory, const std::string& jobId);

// Apaga a pasta de um job falhado (só essa pasta). Nunca lança.
void					RemoveJobDirectory (const std::filesystem::path& projectDirectory, const std::string& jobId) noexcept;

// Exige exatamente um PDF completo em itemDirectory (com subpastas), move-o para <jobDirectory>/<layoutGuid>.pdf,
// apaga itemDirectory e devolve o nome do ficheiro, relativo a jobDirectory.
std::string				AdoptSinglePdf (const std::filesystem::path& jobDirectory, const std::filesystem::path& itemDirectory, const std::string& layoutGuid);

// Verdadeiro se o texto for UTF-8 válido. O DevKit não diz em que codificação vêm alguns nomes char[]; um nome com
// acentos noutra codificação praticamente nunca é UTF-8 válido por acaso.
bool					IsUtf8 (const std::string& text);

// O que dizer ao utilizador, em UTF-8.
std::string				ErrorMessage (const std::exception& error);

// Escreve num ficheiro temporário ao lado e só depois muda o nome.
void					WriteFileAtomically (const std::filesystem::path& file, const std::string& content);

// Recado para o programa Graphic Sync, que o lê logo ou quando abrir: há um projeto com publicações por tratar.
// userDirectory é a pasta do utilizador; o programa trabalha em <userDirectory>/GraphicSync.
void					AnnounceProject (const std::filesystem::path& userDirectory, const std::filesystem::path& projectDirectory, const std::string& jobId);

// Pede ao programa, aberto ou por abrir, que procure atualizações.
void					AnnounceSearch (const std::filesystem::path& userDirectory);

// <userDirectory>/GraphicSync/.archicad/<pid>.json. project vazio: nenhum que se possa reabrir.
void					WriteArchicadState (const std::filesystem::path& userDirectory, unsigned long pid, const std::filesystem::path& program,
											const std::filesystem::path& addon, const std::filesystem::path& project);

// O que o utilizador escolheu da última vez, para a janela abrir igual.
struct Choice {
	std::string				setGuid;
	std::set<std::string>	layoutGuids;
};
Choice					ReadChoice (const std::filesystem::path& projectDirectory);
void					WriteChoice (const std::filesystem::path& projectDirectory, const Choice& choice);

// Onde está o GraphicSync.exe, segundo ele próprio (programa.txt). Vazio se não se souber ou já não existir.
std::filesystem::path	ReadProgramPath (const std::filesystem::path& userDirectory);

}
