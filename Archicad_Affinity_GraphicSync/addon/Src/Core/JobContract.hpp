// Modelo e serialização do job.json (specs/job-contract.md v0.4).
// C++17 puro: não depende da API do Archicad, para poder ser testado em qualquer sistema.
// Todo o texto (std::string) é UTF-8.
#pragma once

#include <string>
#include <vector>

namespace GraphicSync {

// Um desenho (vista) colocado no Layout. Moldura em mm, com a origem no canto superior esquerdo da folha.
struct PlacedDrawing {
	std::string	guid;
	std::string	name;
	double		left = 0.0, top = 0.0, right = 0.0, bottom = 0.0;
};

struct PublishedLayout {
	std::string	sourceLayoutGuid;
	std::string	publisherItemGuid;
	std::string	sourceLayoutId;
	std::string	sourceLayoutName;
	double		pageWidthMm = 0.0;
	double		pageHeightMm = 0.0;
	std::string	outputFile;				// relativo a stagingDirectory, com '/'
	std::vector<PlacedDrawing>	drawings;		// só servem para agrupar; pode faltar algum
};

struct Job {
	std::string	jobId;
	std::string	projectId;
	std::string	archicadVersion;
	std::string	publisherSetGuid;
	std::string	projectDirectory;		// absoluto, com '/'
	std::string	stagingDirectory;		// absoluto, com '/'
	std::vector<PublishedLayout>	publishedLayouts;
};

// Minúsculas e sem chavetas; devolve texto vazio se não for um GUID válido ou se for o GUID nulo.
std::string NormalizeGuid (const std::string& text);

// Devolve os problemas encontrados (vazio = job válido).
std::vector<std::string> ValidateJob (const Job& job);

// O Archicad devolve o nome do Layout já com o ID à frente ("A.01.1 Planta"); aqui fica só o nome.
std::string LayoutNameWithoutId (const std::string& name, const std::string& id);

std::string EscapeJson (const std::string& utf8);
std::string FormatMillimetres (double value);
std::string SerializeJob (const Job& job);


// --- Identidade do Layout --------------------------------------------------------------------------------------------

enum class LayoutResolution {
	Resolved,
	NotALayout,			// nenhuma das vias aponta para um Layout
	Conflict,			// as duas vias apontam para Layouts diferentes
	UnknownLayout		// o GUID não consta da lista de Layouts do projeto
};

struct ResolvedLayout {
	LayoutResolution	status = LayoutResolution::NotALayout;
	std::string			layoutGuid;
};

// direct:		GUID da base de dados indicada pelo próprio item do Publisher (vazio se não for um Layout)
// viaSource:	GUID da base de dados indicada pelo item de origem (sourceGuid; vazio se não houver)
// known:		GUIDs de todos os Layouts do projeto
ResolvedLayout ResolveLayout (const std::string& direct, const std::string& viaSource, const std::vector<std::string>& known);

}
