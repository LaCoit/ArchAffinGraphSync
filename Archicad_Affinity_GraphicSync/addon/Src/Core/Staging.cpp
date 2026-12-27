#include "Staging.hpp"

#include "JobContract.hpp"

#include <algorithm>
#include <fstream>
#include <iterator>
#include <sstream>
#include <stdexcept>
#include <system_error>
#include <vector>

namespace fs = std::filesystem;

namespace GraphicSync {

namespace {

const char ProjectIdHeader[] = "graphicsync-project 1";

std::string LowerExtension (const fs::path& path)
{
	std::string extension = PathToUtf8 (path.extension ());
	std::transform (extension.begin (), extension.end (), extension.begin (), [] (char c) {
		return c >= 'A' && c <= 'Z' ? static_cast<char> (c - 'A' + 'a') : c;
	});
	return extension;
}

fs::path ProjectIdFile (const fs::path& projectDirectory)
{
	return projectDirectory / "addon-project-id.txt";
}

void CreateRealDirectory (const fs::path& directory)
{
	if (fs::is_symlink (fs::symlink_status (directory)))
		throw std::runtime_error ("A pasta é um link simbólico e foi recusada: " + PathToUtf8 (directory));
	fs::create_directory (directory);
	if (!fs::is_directory (directory))
		throw std::runtime_error ("Não foi possível criar a pasta: " + PathToUtf8 (directory));
}

// Verificação mínima: cabeçalho e fim do ficheiro. A validação a sério é do motor.
bool LooksLikeCompletePdf (const fs::path& file)
{
	std::ifstream stream (file, std::ios::binary);
	if (!stream)
		return false;

	std::string head (1024, '\0');
	stream.read (&head[0], static_cast<std::streamsize> (head.size ()));
	head.resize (static_cast<size_t> (stream.gcount ()));
	if (head.find ("%PDF-") == std::string::npos)
		return false;

	stream.clear ();
	stream.seekg (0, std::ios::end);
	const std::streamoff size = stream.tellg ();
	const std::streamoff tailSize = std::min<std::streamoff> (size, 2048);
	stream.seekg (size - tailSize);
	std::string tail (static_cast<size_t> (tailSize), '\0');
	stream.read (&tail[0], tailSize);
	return stream.gcount () == tailSize && tail.find ("%%EOF") != std::string::npos;
}

}


fs::path PathFromUtf8 (const std::string& utf8)
{
#if defined (__cpp_char8_t)
	return fs::path (std::u8string (utf8.begin (), utf8.end ()));
#else
	return fs::u8path (utf8);
#endif
}


std::string PathToUtf8 (const fs::path& path)
{
	const auto text = path.generic_u8string ();		// std::string em C++17, std::u8string em C++20
	return std::string (text.begin (), text.end ());
}


ProjectPlace LocateProject (const fs::path& userDirectory, const fs::path& plnFile)
{
	if (!plnFile.is_absolute ())
		throw std::runtime_error ("O caminho do projeto não é absoluto: " + PathToUtf8 (plnFile));
	if (LowerExtension (plnFile) == ".pla")
		throw std::runtime_error ("Este projeto está aberto a partir de um arquivo (.pla).\n\nUse Ficheiro > Guardar como (File > Save As), "
								  "escolha o tipo Projeto Archicad (.pln), numa pasta sua, e tente outra vez.");
	if (LowerExtension (plnFile) != ".pln")
		throw std::runtime_error ("Só são aceites projetos .pln: " + PathToUtf8 (plnFile));
	if (!userDirectory.is_absolute ())
		throw std::runtime_error ("A pasta do utilizador não é conhecida.");

	// Projetos feitos até à 0.10.0, ao lado do .pln: os documentos do Affinity apontam para lá.
	const fs::path beside = plnFile.parent_path () / "GraphicSync";
	if (fs::exists (beside / "graphicsync.manifest.json"))
		return { beside, PathToUtf8 (plnFile.filename ()), {}, {} };

	ProjectPlace place;
	place.identity = PathToUtf8 (plnFile);
	const fs::path hub = userDirectory / "GraphicSync";
	if (fs::is_directory (hub)) {
		for (const fs::directory_entry& entry : fs::directory_iterator (hub)) {
			if (entry.is_directory () && ReadProjectId (entry.path (), place.identity).status == ProjectIdStatus::SamePln) {
				place.directory = entry.path ();
				return place;
			}
		}
	}

	const auto taken = [] (const fs::path& directory) {
		return fs::exists (ProjectIdFile (directory)) || fs::exists (directory / "graphicsync.manifest.json");
	};
	const std::string name = PathToUtf8 (plnFile.stem ());
	place.directory = hub / PathFromUtf8 (name);
	if (!taken (place.directory))
		return place;
	place.otherPln = ReadProjectId (place.directory, place.identity).plnName;
	int number = 2;
	do {
		place.alternative = hub / PathFromUtf8 (name + " (" + std::to_string (number++) + ")");
	} while (taken (place.alternative));
	if (place.otherPln.empty ())		// projeto de PDFs adicionados à mão
		place.directory = place.alternative;
	return place;
}


ProjectId ReadProjectId (const fs::path& projectDirectory, const std::string& currentPlnName)
{
	const fs::path file = ProjectIdFile (projectDirectory);
	ProjectId result;
	if (!fs::exists (fs::symlink_status (file)))
		return result;

	std::ifstream stream (file, std::ios::binary);
	std::string header, id;
	std::getline (stream, header);
	std::getline (stream, id);
	std::getline (stream, result.plnName);
	result.id = NormalizeGuid (id);
	if (!stream || header != ProjectIdHeader || result.id.empty () || result.plnName.empty ()) {
		result.status = ProjectIdStatus::Invalid;
		return result;
	}
	result.status = result.plnName == currentPlnName ? ProjectIdStatus::SamePln : ProjectIdStatus::OtherPln;
	return result;
}


void WriteProjectId (const fs::path& projectDirectory, const std::string& id, const std::string& plnName)
{
	CreateRealDirectory (projectDirectory);
	WriteFileAtomically (ProjectIdFile (projectDirectory), std::string (ProjectIdHeader) + "\n" + id + "\n" + plnName + "\n");
}


fs::path CreateJobDirectory (const fs::path& projectDirectory, const std::string& jobId)
{
	if (NormalizeGuid (jobId) != jobId || jobId.empty ())
		throw std::runtime_error ("job_id inválido: " + jobId);

	const fs::path staging = projectDirectory / ".staging";
	const fs::path job = staging / jobId;
	CreateRealDirectory (projectDirectory);
	CreateRealDirectory (staging);
	if (fs::exists (fs::symlink_status (job)))
		throw std::runtime_error ("A pasta do job já existe: " + PathToUtf8 (job));
	CreateRealDirectory (job);
	return job;
}


void RemoveJobDirectory (const fs::path& projectDirectory, const std::string& jobId) noexcept
{
	try {
		if (jobId.empty () || NormalizeGuid (jobId) != jobId)
			return;
		std::error_code ignored;
		fs::remove_all (projectDirectory / ".staging" / jobId, ignored);
	} catch (...) {
	}
}


std::string AdoptSinglePdf (const fs::path& jobDirectory, const fs::path& itemDirectory, const std::string& layoutGuid)
{
	if (layoutGuid.empty () || NormalizeGuid (layoutGuid) != layoutGuid)
		throw std::runtime_error ("GUID de Layout inválido: " + layoutGuid);

	std::vector<fs::path> pdfs;
	size_t otherFiles = 0;
	for (const fs::directory_entry& entry : fs::recursive_directory_iterator (itemDirectory)) {
		if (entry.is_directory ())
			continue;
		if (!entry.is_symlink () && entry.is_regular_file () && LowerExtension (entry.path ()) == ".pdf")
			pdfs.push_back (entry.path ());
		else
			++otherFiles;
	}

	if (pdfs.size () != 1) {
		std::ostringstream message;
		message << "Esperava exatamente 1 PDF e encontrei " << pdfs.size () << " (outros ficheiros: " << otherFiles
				<< "). Confirme que o item está em formato PDF no Publisher Set.";
		throw std::runtime_error (message.str ());
	}
	if (!LooksLikeCompletePdf (pdfs.front ()))
		throw std::runtime_error ("O PDF publicado está vazio ou incompleto.");

	const std::string fileName = layoutGuid + ".pdf";
	const fs::path target = jobDirectory / fileName;
	if (fs::exists (fs::symlink_status (target)))
		throw std::runtime_error ("Já existe um PDF para este Layout no job.");
	fs::rename (pdfs.front (), target);

	std::error_code ignored;		// restos não invalidam o job: o contrato só refere output_file
	fs::remove_all (itemDirectory, ignored);
	return fileName;
}


void WriteFileAtomically (const fs::path& file, const std::string& content)
{
	fs::path temporary = file;
	temporary += ".tmp";
	try {
		std::ofstream stream (temporary, std::ios::binary | std::ios::trunc);
		stream.write (content.data (), static_cast<std::streamsize> (content.size ()));
		stream.close ();
		if (!stream)
			throw std::runtime_error ("Não foi possível escrever: " + PathToUtf8 (temporary));
		fs::rename (temporary, file);
	} catch (...) {
		std::error_code ignored;
		fs::remove (temporary, ignored);
		throw;
	}
}


void AnnounceProject (const fs::path& userDirectory, const fs::path& projectDirectory, const std::string& jobId)
{
	if (!userDirectory.is_absolute ())
		throw std::runtime_error ("A pasta do utilizador não é conhecida.");
	const fs::path inbox = userDirectory / "GraphicSync" / ".abrir";
	fs::create_directories (inbox);
	WriteFileAtomically (inbox / (jobId + ".json"), "{\"paths\": [\"" + EscapeJson (PathToUtf8 (projectDirectory)) + "\"]}\n");
}


Choice ReadChoice (const fs::path& projectDirectory)
{
	Choice choice;
	std::ifstream stream (projectDirectory / "addon-escolha.txt", std::ios::binary);
	std::string line;
	while (std::getline (stream, line)) {
		const std::string guid = NormalizeGuid (line);
		if (guid.empty ())
			continue;
		if (choice.setGuid.empty ())
			choice.setGuid = guid;
		else
			choice.layoutGuids.insert (guid);
	}
	return choice;
}


void WriteChoice (const fs::path& projectDirectory, const Choice& choice)
{
	CreateRealDirectory (projectDirectory);
	std::string text = choice.setGuid + "\n";
	for (const std::string& guid : choice.layoutGuids)
		text += guid + "\n";
	WriteFileAtomically (projectDirectory / "addon-escolha.txt", text);
}


fs::path ReadProgramPath (const fs::path& userDirectory)
{
	std::ifstream stream (userDirectory / "GraphicSync" / "programa.txt", std::ios::binary);
	std::string line;
	std::getline (stream, line);
	while (!line.empty () && (line.back () == '\r' || line.back () == ' '))
		line.pop_back ();
	const fs::path program = PathFromUtf8 (line);
	std::error_code ignored;
	return program.is_absolute () && LowerExtension (program) == ".exe" && fs::is_regular_file (program, ignored) ? program : fs::path ();
}

}
