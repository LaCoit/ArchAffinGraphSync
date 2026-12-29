// Testes sem dependências externas. Termina com código 1 se algum falhar.
#include "JobContract.hpp"
#include "Staging.hpp"

#include <fstream>
#include <functional>
#include <iostream>
#include <iterator>
#include <limits>
#include <random>
#include <stdexcept>

namespace fs = std::filesystem;
using namespace GraphicSync;

static int failures = 0;
static int checks = 0;

#define CHECK(condition) do { ++checks; if (!(condition)) { ++failures; std::cerr << "FALHOU linha " << __LINE__ << ": " #condition "\n"; } } while (false)

static bool Throws (const std::function<void ()>& action)
{
	try {
		action ();
	} catch (const std::exception&) {
		return true;
	}
	return false;
}

static const std::string GuidA = "11111111-2222-3333-4444-55555555aaaa";
static const std::string GuidB = "11111111-2222-3333-4444-55555555bbbb";
static const std::string GuidC = "11111111-2222-3333-4444-55555555cccc";

static std::string ReadAll (const fs::path& file)
{
	std::ifstream stream (file, std::ios::binary);
	return std::string (std::istreambuf_iterator<char> (stream), std::istreambuf_iterator<char> ());
}

static void Put (const fs::path& file, const std::string& content)
{
	fs::create_directories (file.parent_path ());
	std::ofstream (file, std::ios::binary) << content;
}

static Job SampleJob ()
{
	Job job;
	job.jobId = GuidA;
	job.projectId = GuidB;
	job.archicadVersion = "30";
	job.publisherSetGuid = GuidC;
	job.projectDirectory = "C:/Projeto/GraphicSync";
	job.stagingDirectory = "C:/Projeto/GraphicSync/.staging/" + GuidA;
	job.publishedLayouts.push_back ({ GuidB, GuidC, "A-101", "Planta \"Técnica\"", 841.0, 594.0, GuidB + ".pdf", { { GuidC, "Corte A", 20.0, 61.75, 305.8, 367.0 } } });
	return job;
}

static void TestLayoutName ()
{
	CHECK (LayoutNameWithoutId ("A.01.1.1 MEP - Basement", "A.01.1.1") == "MEP - Basement");
	CHECK (LayoutNameWithoutId ("MEP - Basement", "A.01.1.1") == "MEP - Basement");
	CHECK (LayoutNameWithoutId ("A.01.10 Corte", "A.01.1") == "A.01.10 Corte");
	CHECK (LayoutNameWithoutId ("A.01", "A.01") == "A.01");
	CHECK (LayoutNameWithoutId ("A.01 ", "A.01") == "A.01 ");
	CHECK (LayoutNameWithoutId ("A.01  ", "A.01") == "A.01  ");
	CHECK (LayoutNameWithoutId ("Planta", "") == "Planta");
}

static void TestGuid ()
{
	CHECK (NormalizeGuid ("{11111111-2222-3333-4444-55555555AAAA}") == GuidA);
	CHECK (NormalizeGuid (GuidA) == GuidA);
	CHECK (NormalizeGuid ("").empty ());
	CHECK (NormalizeGuid ("00000000-0000-0000-0000-000000000000").empty ());
	CHECK (NormalizeGuid ("11111111-2222-3333-4444-55555555aaag").empty ());
	CHECK (NormalizeGuid ("11111111x2222-3333-4444-55555555aaaa").empty ());
}

static void TestResolveLayout ()
{
	const std::vector<std::string> known = { GuidA, GuidB };
	CHECK (ResolveLayout (GuidA, "", known).layoutGuid == GuidA);
	CHECK (ResolveLayout ("", GuidB, known).layoutGuid == GuidB);
	CHECK (ResolveLayout ("11111111-2222-3333-4444-55555555AAAA", GuidA, known).status == LayoutResolution::Resolved);
	CHECK (ResolveLayout (GuidA, GuidB, known).status == LayoutResolution::Conflict);
	CHECK (ResolveLayout ("", "", known).status == LayoutResolution::NotALayout);
	CHECK (ResolveLayout (GuidC, "", known).status == LayoutResolution::UnknownLayout);
	CHECK (ResolveLayout (GuidC, "", known).layoutGuid.empty ());
}

static void TestJson ()
{
	CHECK (EscapeJson ("a\"b\\c\n\t\x01") == "a\\\"b\\\\c\\n\\t\\u0001");
	CHECK (EscapeJson ("São Tomé €") == "São Tomé €");
	CHECK (EscapeJson ("x\xFFy") == "x\\ufffdy");
	CHECK (EscapeJson ("\xC3") == "\\ufffd");
	CHECK (EscapeJson ("\xED\xA0\x80") == "\\ufffd\\ufffd\\ufffd");

	CHECK (FormatMillimetres (841.0) == "841");
	CHECK (FormatMillimetres (840.99999999) == "841");
	CHECK (FormatMillimetres (297.05) == "297.05");
	CHECK (FormatMillimetres (0.007) == "0.007");

	const std::string expected =
		"{\n"
		"  \"protocol_version\": \"0.4\",\n"
		"  \"job_id\": \"" + GuidA + "\",\n"
		"  \"command\": \"process_published_layouts\",\n"
		"  \"project_id\": \"" + GuidB + "\",\n"
		"  \"archicad_version\": \"30\",\n"
		"  \"publisher_set_guid\": \"" + GuidC + "\",\n"
		"  \"project_directory\": \"C:/Projeto/GraphicSync\",\n"
		"  \"staging_directory\": \"C:/Projeto/GraphicSync/.staging/" + GuidA + "\",\n"
		"  \"published_layouts\": [\n"
		"    {\n"
		"      \"source_layout_guid\": \"" + GuidB + "\",\n"
		"      \"publisher_item_guid\": \"" + GuidC + "\",\n"
		"      \"source_layout_id\": \"A-101\",\n"
		"      \"source_layout_name\": \"Planta \\\"Técnica\\\"\",\n"
		"      \"page_width_mm\": 841,\n"
		"      \"page_height_mm\": 594,\n"
		"      \"output_file\": \"" + GuidB + ".pdf\",\n"
		"      \"drawings\": [\n"
		"        { \"guid\": \"" + GuidC + "\", \"name\": \"Corte A\", \"bounds_mm\": [20, 61.75, 305.8, 367] }\n"
		"      ]\n"
		"    }\n"
		"  ]\n"
		"}\n";
	CHECK (SerializeJob (SampleJob ()) == expected);
}

static void TestValidation ()
{
	CHECK (ValidateJob (SampleJob ()).empty ());

	const auto isRefused = [] (const std::function<void (Job&)>& change) {
		Job job = SampleJob ();
		change (job);
		return !ValidateJob (job).empty ();
	};
	CHECK (isRefused ([] (Job& j) { j.publishedLayouts.clear (); }));
	CHECK (isRefused ([] (Job& j) { j.publishedLayouts.push_back (j.publishedLayouts[0]); }));
	CHECK (isRefused ([] (Job& j) { j.publishedLayouts[0].outputFile = "../fora.pdf"; }));
	CHECK (isRefused ([] (Job& j) { j.publishedLayouts[0].outputFile = "/etc/x.pdf"; }));
	CHECK (isRefused ([] (Job& j) { j.publishedLayouts[0].outputFile = "C:x.pdf"; }));
	CHECK (isRefused ([] (Job& j) { j.publishedLayouts[0].outputFile = "a\\b.pdf"; }));
	CHECK (isRefused ([] (Job& j) { j.publishedLayouts[0].pageWidthMm = 0.0; }));
	CHECK (isRefused ([] (Job& j) { j.publishedLayouts[0].pageHeightMm = std::numeric_limits<double>::quiet_NaN (); }));
	CHECK (isRefused ([] (Job& j) { j.publishedLayouts[0].sourceLayoutGuid = ""; }));
	CHECK (isRefused ([] (Job& j) { j.stagingDirectory = "C:/Outro"; }));
	CHECK (isRefused ([] (Job& j) { j.projectId = ""; }));
}

static void TestFiles (const fs::path& root)
{
	const std::string pdf = "%PDF-1.7\nconteudo\n%%EOF\n";

	// Caminhos com acentos e espaços.
	const std::string accented = "Projeto São Tomé";
	const fs::path pln = root / PathFromUtf8 (accented) / "Casa.PLN";
	CHECK (PathToUtf8 (PathFromUtf8 (accented)) == accented);
	const fs::path user = root / "pessoa", hub = user / "GraphicSync";
	const fs::path project = LocateProject (user, pln).directory;
	CHECK (project == hub / "Casa");
	fs::create_directories (hub);
	CHECK (Throws ([&] { LocateProject (user, root / "Casa.pla"); }));
	CHECK (Throws ([&] { LocateProject (user, "Casa.pln"); }));
	fs::create_directories (pln.parent_path ());

	// ID do projeto.
	CHECK (ReadProjectId (project, "Casa.pln").status == ProjectIdStatus::Missing);
	WriteProjectId (project, GuidA, "Casa.pln");
	CHECK (ReadProjectId (project, "Casa.pln").status == ProjectIdStatus::SamePln);
	CHECK (ReadProjectId (project, "Casa.pln").id == GuidA);
	CHECK (ReadProjectId (project, "Outra.pln").status == ProjectIdStatus::OtherPln);
	CHECK (ReadProjectId (project, "Outra.pln").plnName == "Casa.pln");
	Put (project / "addon-project-id.txt", "lixo");
	CHECK (ReadProjectId (project, "Casa.pln").status == ProjectIdStatus::Invalid);

	// Pasta do job.
	const fs::path job = CreateJobDirectory (project, GuidA);
	CHECK (job == project / ".staging" / GuidA);
	CHECK (fs::is_directory (job));
	CHECK (Throws ([&] { CreateJobDirectory (project, GuidA); }));
	CHECK (Throws ([&] { CreateJobDirectory (project, "../fora"); }));

	// Um único PDF, mesmo dentro de subpastas e com outros ficheiros ao lado.
	Put (job / "item_001" / "Subpasta" / "A-101 Planta.PDF", pdf);
	Put (job / "item_001" / "registo.txt", "x");
	CHECK (AdoptSinglePdf (job, job / "item_001", GuidB) == GuidB + ".pdf");
	CHECK (ReadAll (job / (GuidB + ".pdf")) == pdf);
	CHECK (!fs::exists (job / "item_001"));

	fs::create_directory (job / "vazio");
	CHECK (Throws ([&] { AdoptSinglePdf (job, job / "vazio", GuidC); }));
	Put (job / "dois" / "1.pdf", pdf);
	Put (job / "dois" / "2.pdf", pdf);
	CHECK (Throws ([&] { AdoptSinglePdf (job, job / "dois", GuidC); }));
	Put (job / "cortado" / "1.pdf", "%PDF-1.7\nmeio");
	CHECK (Throws ([&] { AdoptSinglePdf (job, job / "cortado", GuidC); }));
	Put (job / "repetido" / "1.pdf", pdf);
	CHECK (Throws ([&] { AdoptSinglePdf (job, job / "repetido", GuidB); }));

	// Escrita atómica: substitui e não deixa temporário.
	WriteFileAtomically (job / "job.json", "1");
	WriteFileAtomically (job / "job.json", "2");
	CHECK (ReadAll (job / "job.json") == "2");
	CHECK (!fs::exists (job / "job.json.tmp"));
	CHECK (Throws ([&] { WriteFileAtomically (job / "nao-existe" / "job.json", "1"); }));

	// Recado para o programa: um ficheiro por job, com o caminho do projeto.
	AnnounceProject (root / "utilizador", project, GuidA);
	CHECK (ReadAll (root / "utilizador" / "GraphicSync" / ".abrir" / (std::string (GuidA) + ".json"))
		   == "{\"paths\": [\"" + EscapeJson (PathToUtf8 (project)) + "\"]}\n");
	CHECK (Throws ([&] { AnnounceProject ("", project, GuidA); }));

	AnnounceSearch (root / "utilizador");
	CHECK (ReadAll (root / "utilizador" / "GraphicSync" / ".abrir" / "procurar.json") == "{\"paths\": [\"--procurar\"]}\n");
	WriteArchicadState (root / "utilizador", 42, root / "Archicad.exe", root / "GraphicSync.apx", "");
	CHECK (ReadAll (root / "utilizador" / "GraphicSync" / ".archicad" / "42.json")
		   == "{\"program\": \"" + EscapeJson (PathToUtf8 (root / "Archicad.exe")) + "\", \"addon\": \""
			  + EscapeJson (PathToUtf8 (root / "GraphicSync.apx")) + "\", \"project\": \"\"}\n");
	CHECK (Throws ([&] { WriteArchicadState ("", 42, "", "", ""); }));

	{
	const fs::path person = root / "outra pessoa", place = person / "GraphicSync";
	// Cada .pln tem a sua pasta; dois com o mesmo nome não se misturam sem perguntar.
	fs::create_directories (place / "Casa");
	CHECK (LocateProject (person, pln).directory == place / "Casa" && LocateProject (person, pln).otherPln.empty ());
	WriteProjectId (place / "Casa", GuidA, LocateProject (person, pln).identity);
	CHECK (LocateProject (person, pln).directory == place / "Casa" && LocateProject (person, pln).otherPln.empty ());
	const ProjectPlace other = LocateProject (person, root / "outra obra" / "Casa.pln");
	CHECK (other.otherPln == PathToUtf8 (pln) && other.alternative == place / "Casa (2)");
	Put (root / "antiga" / "GraphicSync" / "graphicsync.manifest.json", "{}");
	CHECK (LocateProject (person, root / "antiga" / "Casa.pln").directory == root / "antiga" / "GraphicSync");
	const fs::path old = root / "antiga" / "GraphicSync";
	WriteProjectId (old, GuidA, "Casa.pln");
	CHECK (LocateProject (person, root / "antiga" / "Casa.pln").otherPln.empty ());
	const ProjectPlace variant = LocateProject (person, root / "antiga" / "Casa - variante.pln");
	CHECK (variant.directory == old && variant.otherPln == "Casa.pln" && variant.alternative == place / "Casa - variante");
	WriteProjectId (variant.alternative, GuidB, variant.hubIdentity);		// respondeu que é outro: não volta a perguntar
	CHECK (LocateProject (person, root / "antiga" / "Casa - variante.pln").directory == variant.alternative);
	CHECK (IsUtf8 ("Planta") && IsUtf8 ("") && IsUtf8 ("Al\xC3\xA7" "ado") && !IsUtf8 ("Al\xE7" "ado") && !IsUtf8 ("fim\xC3"));
	// Ficheiro vazio ou ilegível: nunca outra pasta em silêncio.
	Put (place / "Torre" / "addon-project-id.txt", "");
	CHECK (LocateProject (person, root / "Torre.pln").directory == place / "Torre" && LocateProject (person, root / "Torre.pln").otherPln.empty ());
#ifndef _WIN32
	// Ocupado: pode ser o deste .pln, com outro nome.
	Put (place / "Ponte" / "addon-project-id.txt", "x");
	fs::permissions (place / "Ponte" / "addon-project-id.txt", fs::perms::none);
	CHECK (Throws ([&] { LocateProject (person, root / "Ponte final.pln"); }));
	fs::permissions (place / "Ponte" / "addon-project-id.txt", fs::perms::owner_all);
	CHECK (LocateProject (person, root / "Ponte final.pln").directory == place / "Ponte final");
#endif
	// Uma cópia de segurança dentro da mesma pasta não passa a ser o projeto.
	WriteProjectId (place / "Backup Casa", GuidA, PathToUtf8 (pln));
	CHECK (LocateProject (person, pln).directory == place / "Casa");
	CHECK (LocateProject (person, root / "Projeto final .pln").directory == place / "Projeto final");
	Put (place / "Mapa" / "graphicsync.manifest.json", "{}");
	CHECK (LocateProject (person, root / "Mapa.pln").directory == place / "Mapa (2)");
	}

	// Escolha da última vez.
	CHECK (ReadChoice (project).setGuid.empty ());
	Choice choice;
	choice.setGuid = GuidA;
	choice.layoutGuids = { GuidB, GuidC };
	WriteChoice (project, choice);
	CHECK (ReadChoice (project).setGuid == GuidA && ReadChoice (project).layoutGuids == choice.layoutGuids);

	// Programa: só um .exe que exista.
	CHECK (ReadProgramPath (root / "utilizador").empty ());
	Put (root / "utilizador" / "GraphicSync.exe", "x");
	Put (root / "utilizador" / "GraphicSync" / "programa.txt", PathToUtf8 (root / "utilizador" / "GraphicSync.exe") + "\r\n");
	CHECK (ReadProgramPath (root / "utilizador") == root / "utilizador" / "GraphicSync.exe");
	Put (root / "utilizador" / "GraphicSync" / "programa.txt", PathToUtf8 (root / "utilizador" / "nao-existe.exe"));
	CHECK (ReadProgramPath (root / "utilizador").empty ());

	// Limpeza: só a pasta do job.
	RemoveJobDirectory (project, "..");
	CHECK (fs::exists (job));
	RemoveJobDirectory (project, GuidA);
	CHECK (!fs::exists (job));
	CHECK (fs::exists (project / ".staging"));

	// Links simbólicos são recusados (no Windows a criação pode exigir privilégios).
	std::error_code error;
	fs::create_directory (root / "real");
	fs::create_directory (root / "outro");
	fs::create_directory_symlink (root / "real", root / "outro" / "GraphicSync", error);
	if (!error)
		CHECK (Throws ([&] { CreateJobDirectory (root / "outro" / "GraphicSync", GuidB); }));
	else
		std::cout << "aviso: teste de link simbólico ignorado neste sistema\n";
}

int main ()
{
	const fs::path root = fs::temp_directory_path () / ("graphicsync-tests-" + std::to_string (std::random_device {} ()));
	fs::create_directories (root);
	try {
		TestGuid ();
		TestLayoutName ();
		TestResolveLayout ();
		TestJson ();
		TestValidation ();
		TestFiles (root);
	} catch (const std::exception& e) {
		++failures;
		std::cerr << "FALHOU com exceção: " << e.what () << "\n";
	}
	std::error_code ignored;
	fs::remove_all (root, ignored);

	std::cout << checks << " verificações, " << failures << " falhas\n";
	return failures == 0 ? 0 : 1;
}
