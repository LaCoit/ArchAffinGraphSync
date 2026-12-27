'use strict';

// Graphic Sync: importa-se uma vez. O código verdadeiro é o graphicsync.js que o programa Graphic Sync mantém
// atual em <utilizador>/GraphicSync; por isso este ficheiro não precisa de mudar com as versões.
const { Application } = require('/application.js');
const { FileSystemApi } = require('/fs.js');

const home = /^[a-z]:\\[^\\]+\\[^\\]+/i.exec(Application.userDesktopPath);
const folder = `${home ? home[0] : ''}\\GraphicSync`, path = `${folder}\\graphicsync.js`;
let problem = '';
try {
    if (!FileSystemApi.exists(path))
        problem = 'Abra o programa Graphic Sync uma vez e execute outra vez.';
} catch {
    problem = `O Affinity ainda não tem acesso à pasta\n${folder}\n\n`
        + 'Adicione-a em Configurações > Scripts > Acesso ao sistema de arquivos (só uma vez) e execute outra vez.';
}
if (problem)
    Application.alert(problem, 'Graphic Sync');
else
    require(path);
